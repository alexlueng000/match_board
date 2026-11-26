"""Add an optional staff note for existing and new players."""
from alembic import op
import sqlalchemy as sa

revision = "54f8c721ba09"
down_revision = "2c3d4e5f6071"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("staff_note", sa.String(200), nullable=True))


def downgrade():
    op.drop_column("users", "staff_note")
