"""Validate the new migration independently of older MySQL-only migrations."""
import importlib.util
from pathlib import Path
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text


def test_special_award_migration_creates_auditable_records():
    path = Path(__file__).parents[1] / "migrations/versions/2c3d4e5f6071_special_awards.py"
    spec = importlib.util.spec_from_file_location("special_award_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE admins (id INTEGER PRIMARY KEY)"))
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
            schema = inspect(conn)
            assert "special_awards" in schema.get_table_names()
            assert {c["name"] for c in schema.get_columns("special_awards")} == {
                "id", "request_id", "request_payload", "user_id", "kind", "date", "quantity", "created_by", "created_at"}
            assert schema.get_unique_constraints("special_awards")[0]["column_names"] == ["request_id"]
            assert {fk["referred_table"] for fk in schema.get_foreign_keys("special_awards")} == {"users", "admins"}
            migration.downgrade()
            assert "special_awards" not in inspect(conn).get_table_names()
    engine.dispose()
