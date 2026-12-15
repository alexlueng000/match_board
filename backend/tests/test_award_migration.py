"""Regression coverage for upgrading persisted award configuration."""
import importlib.util
from pathlib import Path

from sqlalchemy import create_engine, text


def test_award_migration_preserves_history_and_custom_rules(monkeypatch):
    path = Path(__file__).parents[1] / "migrations/versions/1b2c3d4e5f60_update_award_defaults.py"
    spec = importlib.util.spec_from_file_location("award_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE prizes (code TEXT PRIMARY KEY, name TEXT, enabled BOOLEAN, stock INTEGER, version INTEGER, exchange_points INTEGER, deleted BOOLEAN)"))
        conn.execute(text("CREATE TABLE prize_rules (`key` TEXT PRIMARY KEY, prize_code TEXT, quantity INTEGER)"))
        conn.execute(text("CREATE TABLE rewards (reward_type TEXT, reward_name TEXT)"))
        conn.execute(text("INSERT INTO prizes VALUES ('REGULAR_70_OFF', '常规赛七折门票', 1, 8, 3, 1, 0), ('GTO_TICKET', 'GTO赛事门票', 1, NULL, 0, 6, 0)"))
        conn.execute(text("INSERT INTO prize_rules VALUES ('regular_third', 'REGULAR_70_OFF', 1), ('gto_champion_tickets', 'GTO_TICKET', 2), ('gto_champion_gift', 'GIFT', 1)"))
        conn.execute(text("INSERT INTO rewards VALUES ('REGULAR_70_OFF', '常规赛七折门票')"))
        monkeypatch.setattr(migration.op, "get_bind", lambda: conn)
        migration.upgrade()
        assert conn.execute(text("SELECT prize_code, quantity FROM prize_rules WHERE `key`='regular_third'")).one() == ('REGULAR_60_OFF', 1)
        assert conn.execute(text("SELECT quantity FROM prize_rules WHERE `key`='gto_champion_tickets'")).scalar_one() == 1
        assert conn.execute(text("SELECT name, stock, exchange_points FROM prizes WHERE code='REGULAR_60_OFF'")).one() == ('常规赛六折门票', 8, 1)
        assert conn.execute(text("SELECT reward_type, reward_name FROM rewards")).one() == ('REGULAR_70_OFF', '常规赛七折门票')
        conn.execute(text("UPDATE prize_rules SET prize_code='CUSTOM', quantity=3 WHERE `key`='regular_third'"))
        conn.execute(text("UPDATE prize_rules SET quantity=4 WHERE `key`='gto_champion_tickets'"))
        migration.upgrade()
        assert conn.execute(text("SELECT prize_code, quantity FROM prize_rules WHERE `key`='regular_third'")).one() == ('CUSTOM', 3)
        assert conn.execute(text("SELECT quantity FROM prize_rules WHERE `key`='gto_champion_tickets'")).scalar_one() == 4
    engine.dispose()


def test_regular_podium_upgrade(monkeypatch):
    path = Path(__file__).parents[1] / "migrations/versions/5f60718293a4_regular_podium.py"
    spec = importlib.util.spec_from_file_location("regular_podium", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    with create_engine("sqlite://").begin() as conn:
        monkeypatch.setattr(migration.op, "get_bind", lambda: conn)
        conn.execute(text("CREATE TABLE prizes (code TEXT, enabled BOOLEAN, deleted BOOLEAN)"))
        conn.execute(text("INSERT INTO prizes VALUES ('REGULAR_TICKET',1,0), ('REGULAR_50_OFF',1,0)"))
        conn.execute(text("CREATE TABLE prize_rules (`key` TEXT, prize_code TEXT, quantity INTEGER)"))
        conn.execute(text("INSERT INTO prize_rules VALUES ('regular_second','REGULAR_50_OFF',1), ('regular_third','REGULAR_60_OFF',1)"))
        query = text("SELECT prize_code, quantity FROM prize_rules ORDER BY `key`")
        migration.upgrade()
        assert conn.execute(query).all() == [('REGULAR_TICKET', 1), ('REGULAR_50_OFF', 1)]
        conn.execute(text("UPDATE prize_rules SET prize_code='CUSTOM' WHERE `key`='regular_second'"))
        conn.execute(text("UPDATE prize_rules SET prize_code='REGULAR_60_OFF', quantity=2 WHERE `key`='regular_third'"))
        migration.upgrade()
        assert conn.execute(query).all() == [('CUSTOM', 1), ('REGULAR_60_OFF', 2)]
