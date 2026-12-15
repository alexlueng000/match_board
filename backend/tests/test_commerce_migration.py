"""V2 migration compatibility and persisted financial constraints."""
import os
import subprocess
import sys
from pathlib import Path
import pytest
from sqlalchemy import MetaData, create_engine, inspect, select, text, update
from sqlalchemy.exc import IntegrityError
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

os.environ.setdefault('DATABASE_URL', 'sqlite://')
os.environ.setdefault('JWT_SECRET', 'test-secret-that-is-at-least-32-characters')
os.environ.setdefault('ADMIN_PASSWORD', 'test-password-123456')

V2_TABLES = {'wallets', 'wallet_transactions', 'ticket_products', 'recharge_plans', 'user_coupons', 'orders', 'tickets', 'refunds'}


def test_v2_upgrade_preserves_v1_data_and_matches_models(tmp_path):
    from app.db import Base
    url = 'sqlite:///' + str(tmp_path / 'v2.sqlite')
    engine = create_engine(url)
    legacy = MetaData()
    for table in Base.metadata.sorted_tables:
        if table.name not in V2_TABLES:
            table.to_metadata(legacy)
    legacy.create_all(engine)
    with engine.begin() as c:
        c.execute(text("INSERT INTO admins (id,username,password_hash,token_version,failed_attempts) VALUES (1,'existing','hash',0,0)"))
        c.execute(text("INSERT INTO users (id,member_code,nickname,openid,created_at) VALUES (1,'V1001','旧会员','old-openid','2026-10-01')"))
        c.execute(text("INSERT INTO point_logs (user_id,month_key,points_change,source_type,remark,operator_id,created_at) VALUES (1,'2026-10',12,'manual_adjust','旧积分',1,'2026-10-01')"))
        c.execute(text("INSERT INTO rewards (id,user_id,reward_type,reward_name,status,redeem_code,issued_at,stock_reserved,remark) VALUES (1,1,'REGULAR_HALF','旧五折奖励','pending','ABCDEF1234','2026-10-01',0,'历史奖励')"))
        c.execute(text("INSERT INTO prizes (code,name,enabled,stock,version,deleted) VALUES ('OLD','旧奖品',1,7,2,0)"))
        c.execute(text("UPDATE users SET staff_note='保留玩家备注' WHERE id=1"))
    def snapshot():
        with engine.connect() as c:
            return {name: c.execute(select(table)).fetchall() for name, table in legacy.tables.items()}
    before = snapshot()
    env = {**os.environ, 'DATABASE_URL': url, 'JWT_SECRET': 'migration-test-secret-at-least-32-characters', 'ADMIN_PASSWORD': 'migration-test-password'}
    def migrate(command, revision):
        result = subprocess.run([sys.executable, '-m', 'alembic', command, revision], cwd=Path(__file__).parents[1], env=env, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
    migrate('stamp', '54f8c721ba09')
    migrate('upgrade', 'head')
    assert snapshot() == before
    assert V2_TABLES.issubset(inspect(engine).get_table_names())
    with engine.connect() as c:
        assert compare_metadata(MigrationContext.configure(c), Base.metadata) == []
        assert c.execute(text('SELECT code,price FROM ticket_products ORDER BY price')).all() == [('REGULAR_TICKET', 3680), ('GTO_TICKET', 7800)]
        assert c.execute(text('SELECT pay_amount,bonus_amount FROM recharge_plans ORDER BY sort')).all() == [(50000, 10000), (100000, 30000)]
        for table in V2_TABLES - {'ticket_products', 'recharge_plans'}:
            assert c.execute(text(f'SELECT COUNT(*) FROM {table}')).scalar() == 0
    migrate('upgrade', 'head')
    assert snapshot() == before
    # Roll back only the commerce branch, keeping the production staff notes.
    migrate('downgrade', '4e5f60718293@2c3d4e5f6071')
    assert not (V2_TABLES & set(inspect(engine).get_table_names()))
    assert snapshot() == before
    migrate('upgrade', 'head')
    assert snapshot() == before
    engine.dispose()


@pytest.fixture()
def database():
    from app.db import Base, Admin, User, TicketProduct, RechargePlan
    engine = create_engine('sqlite://')
    from sqlalchemy import event
    @event.listens_for(engine, 'connect')
    def foreign_keys(connection, _):
        connection.execute('PRAGMA foreign_keys=ON')
    Base.metadata.create_all(engine)
    with engine.begin() as c:
        c.execute(Admin.__table__.insert(), dict(id=1,username='admin',password_hash='hash'))
        c.execute(User.__table__.insert(), dict(id=1,member_code='M1',nickname='会员'))
        c.execute(TicketProduct.__table__.insert(), dict(id=1,code='REGULAR',name='常规赛',event_type='regular',price=3680))
        c.execute(RechargePlan.__table__.insert(), dict(id=1,code='PLAN',name='500送100',pay_amount=50000,bonus_amount=10000))
    yield engine
    engine.dispose()


def test_wallet_unique_owner_nonnegative_and_foreign_keys(database):
    from app.db import Wallet
    def insert(**values):
        with database.begin() as c:
            c.execute(Wallet.__table__.insert(), values)
    insert(user_id=1)
    for values in [dict(user_id=1), dict(user_id=99)]:
        with pytest.raises(IntegrityError): insert(**values)
    for field in ('cash_balance', 'bonus_balance'):
        with pytest.raises(IntegrityError), database.begin() as c:
            c.execute(update(Wallet).where(Wallet.user_id == 1).values(**{field: -1}))


def test_order_ticket_and_ledger_constraints(database):
    from app.db import Order, Ticket, WalletTransaction
    order = dict(user_id=1,request_id='purchase-1',order_type='ticket',product_id=1,product_name='常规赛',original_amount=3680,pay_amount=3680,payment_method='balance')
    def insert(table, values):
        with database.begin() as c:
            return c.execute(table.insert(), values).inserted_primary_key[0]
    oid = insert(Order.__table__, order)
    with pytest.raises(IntegrityError): insert(Order.__table__, order)
    for patch in [dict(request_id='wrong-amount',pay_amount=1),dict(request_id='wrong-state',status='invented'),dict(request_id='no-product',product_id=None)]:
        with pytest.raises(IntegrityError): insert(Order.__table__, {**order, **patch})
    ticket = dict(user_id=1,order_id=oid,product_id=1,event_type='regular')
    insert(Ticket.__table__, ticket)
    with pytest.raises(IntegrityError): insert(Ticket.__table__, ticket)
    ledger = dict(user_id=1,type='ticket_purchase',amount=-3680,cash_change=-3680,bonus_change=0,cash_balance_after=100,bonus_balance_after=0,source_type='order',source_id=str(oid),order_id=oid,idempotency_key='pay-1')
    insert(WalletTransaction.__table__, ledger)
    with pytest.raises(IntegrityError): insert(WalletTransaction.__table__, ledger)
    with pytest.raises(IntegrityError): insert(WalletTransaction.__table__, {**ledger,'idempotency_key':'pay-2','amount':-1})


def test_identifiers_are_random_and_money_columns_are_integers():
    from app.db import Base, order_number, ticket_number, redeem_token
    from sqlalchemy import Integer
    for factory in (order_number, ticket_number, redeem_token):
        values = {factory() for _ in range(1000)}
        assert len(values) == 1000
        assert min(map(len, values)) >= (32 if factory is order_number else 33)
        if factory is order_number:
            assert max(map(len, values)) <= 32
    for name in V2_TABLES:
        for column in Base.metadata.tables[name].columns:
            if any(part in column.name for part in ('amount','balance','price','change','paid')) and column.name not in {'paid_at','payment_method'}:
                assert isinstance(column.type, Integer), (name, column.name)


def test_mysql_upgrade_sql_is_additive():
    import importlib.util
    from io import StringIO
    from alembic.operations import Operations
    path = Path(__file__).parents[1] / 'migrations/versions/3d4e5f607182_v2_commerce_core.py'
    spec = importlib.util.spec_from_file_location('v2_migration', path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    output = StringIO()
    context = MigrationContext.configure(dialect_name='mysql', opts={'as_sql': True, 'output_buffer': output})
    with Operations.context(context):
        migration.upgrade()
    sql = output.getvalue()
    assert sql.count('CREATE TABLE') == 8
    assert 'ALTER TABLE' not in sql and 'DROP TABLE' not in sql
    assert 'INSERT INTO ticket_products' in sql and 'INSERT INTO recharge_plans' in sql
    assert 'BIGINT' in sql and 'FOREIGN KEY' in sql and 'CHECK' in sql
