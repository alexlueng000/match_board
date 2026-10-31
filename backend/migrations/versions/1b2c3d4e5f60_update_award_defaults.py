"""Use one GTO champion ticket and a sixty-percent regular third-place ticket.

Historical rewards and administrator-customized rules remain unchanged.
"""
from alembic import op
import sqlalchemy as sa

revision = "1b2c3d4e5f60"
down_revision = "f96dc14a832b"
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    # Keep the old prize for outstanding rewards; carry forward its inventory
    # and exchange settings to the replacement rather than resetting them.
    conn.execute(sa.text("""
        INSERT INTO prizes (code, name, enabled, stock, version, exchange_points, deleted)
        SELECT 'REGULAR_60_OFF', '常规赛六折门票', enabled, stock, 0, exchange_points, deleted
        FROM prizes WHERE code = 'REGULAR_70_OFF'
        AND NOT EXISTS (SELECT 1 FROM prizes WHERE code = 'REGULAR_60_OFF')
    """))
    conn.execute(sa.text("""
        UPDATE prize_rules SET prize_code = 'REGULAR_60_OFF'
        WHERE `key` = 'regular_third' AND prize_code = 'REGULAR_70_OFF'
        AND EXISTS (SELECT 1 FROM prizes WHERE code = 'REGULAR_60_OFF')
    """))
    conn.execute(sa.text("""
        UPDATE prize_rules SET quantity = 1
        WHERE `key` = 'gto_champion_tickets' AND prize_code = 'GTO_TICKET' AND quantity = 2
    """))
    # Invalidate open settings forms so stale saves cannot restore old rules.
    conn.execute(sa.text("UPDATE prizes SET version = version + 1"))


def downgrade():
    # Award configuration is business data; do not undo subsequent admin edits
    # or delete prizes that may already have reward/history references.
    pass
