"""Exercise the upgrade against a disposable database containing old data."""
import os
import subprocess
import sys
from pathlib import Path
from sqlalchemy import create_engine, text, inspect, MetaData


def test_exchange_migration_preserves_existing_members_points_and_stock(tmp_path):
    url = "sqlite:///" + str(tmp_path / "migration.sqlite3").replace("\\", "/")
    env = {**os.environ, "DATABASE_URL": url, "JWT_SECRET": "migration-test-secret-at-least-32-characters", "ADMIN_PASSWORD": "migration-password"}
    root = Path(__file__).resolve().parents[1]
    def migrate(action, revision):
        result = subprocess.run([sys.executable, "-m", "alembic", action, revision], cwd=root, env=env, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
    engine = create_engine(url)
    # Historical migrations target MySQL ALTER CONSTRAINT. Recreate the previous
    # schema in this disposable SQLite database, then exercise the new upgrade.
    from app.db import Base
    legacy = MetaData()
    for table in Base.metadata.sorted_tables:
        if table.name not in {"exchange_orders", "special_awards", "wallets", "wallet_transactions", "ticket_products", "recharge_plans", "user_coupons", "orders", "tickets", "refunds"}:
            table.to_metadata(legacy)
    legacy.tables["prizes"]._columns.remove(legacy.tables["prizes"].c.exchange_points)
    legacy.tables["prizes"]._columns.remove(legacy.tables["prizes"].c.deleted)
    members = legacy.tables["users"]
    new_columns = {"admin_id", "admin_granted_by", "admin_changed_at", "staff_note"}
    for constraint in list(members.constraints):
        if any(column.name in new_columns for column in constraint.columns):
            members.constraints.remove(constraint)
    for foreign_key in list(members.foreign_keys):
        if foreign_key.parent.name in new_columns:
            members.foreign_keys.remove(foreign_key)
    for name in new_columns:
        members._columns.remove(members.c[name])
    legacy.tables["rewards"].c.operated_by.nullable = False
    legacy.tables["inventory_logs"].c.operator_id.nullable = False
    legacy.create_all(engine)
    migrate("stamp", "c8a9d230e715")
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO admins (id,username,password_hash,token_version,failed_attempts) VALUES (1,'migration-admin','test-hash',0,0)"))
        connection.execute(text("INSERT INTO users (id,member_code,nickname,created_at) VALUES (1,'OLD001','existing-member','2026-10-01 12:00:00')"))
        connection.execute(text("INSERT INTO prizes (code,name,enabled,stock,version) VALUES ('REGULAR_TICKET','old-ticket',1,7,2)"))
        connection.execute(text("INSERT INTO point_logs (user_id,month_key,points_change,source_type,remark,operator_id,created_at) VALUES (1,'2026-10',12,'manual_adjust','old-points',1,'2026-10-01 12:00:00')"))
    engine.dispose()
    migrate("upgrade", "head")
    engine = create_engine(url)
    with engine.connect() as connection:
        assert connection.execute(text("SELECT nickname FROM users WHERE id=1")).scalar() == "existing-member"
        assert connection.execute(text("SELECT SUM(points_change) FROM point_logs WHERE user_id=1")).scalar() == 12
        assert tuple(connection.execute(text("SELECT stock,version,exchange_points FROM prizes WHERE code='REGULAR_TICKET'")).one()) == (7, 3, 5)  # V1 award-default migration increments inventory version.
        assert connection.execute(text("SELECT admin_id FROM users WHERE id=1")).scalar() is None
    assert {"admin_id", "admin_granted_by", "admin_changed_at"}.issubset({c["name"] for c in inspect(engine).get_columns("users")})
    assert "exchange_orders" in inspect(engine).get_table_names()
    engine.dispose()
