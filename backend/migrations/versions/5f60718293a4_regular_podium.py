"""Update standard regular awards without rewriting issued rewards."""
from alembic import op
import sqlalchemy as sa

revision = "5f60718293a4"
down_revision = ("4e5f60718293", "54f8c721ba09")
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    for key, old, new in (
        ("regular_second", "REGULAR_50_OFF", "REGULAR_TICKET"),
        ("regular_third", "REGULAR_60_OFF", "REGULAR_50_OFF"),
    ):
        conn.execute(sa.text("""
            UPDATE prize_rules SET prize_code = :new_code
            WHERE `key` = :rule_key AND quantity = 1 AND prize_code = :old_code
            AND EXISTS (SELECT 1 FROM prizes WHERE code = :new_code
                        AND enabled = 1 AND deleted = 0)
        """), {"rule_key": key, "old_code": old, "new_code": new})


def downgrade():
    # Previously customized rules cannot be distinguished from the new defaults.
    pass
