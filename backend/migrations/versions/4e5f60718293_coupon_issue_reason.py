"""Persist coupon issuance reason without changing V1 rewards."""
from alembic import op
import sqlalchemy as sa
revision = '4e5f60718293'
down_revision = '3d4e5f607182'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('user_coupons', sa.Column('remark', sa.String(500), nullable=False, server_default=''))


def downgrade():
    op.drop_column('user_coupons', 'remark')
