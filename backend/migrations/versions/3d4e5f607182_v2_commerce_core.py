"""Add V2 commerce tables without altering V1 records."""
from alembic import op
import sqlalchemy as sa

revision = "3d4e5f607182"
down_revision = "2c3d4e5f6071"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('recharge_plans',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=40), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('pay_amount', sa.BigInteger(), nullable=False),
    sa.Column('bonus_amount', sa.BigInteger(), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='active', nullable=False),
    sa.Column('sort', sa.Integer(), server_default='0', nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("status IN ('active','inactive')", name='ck_plan_status'),
    sa.CheckConstraint('pay_amount > 0 AND bonus_amount >= 0', name='ck_plan_amounts'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('code')
    )
    op.create_table('ticket_products',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=40), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('event_type', sa.String(length=20), nullable=False),
    sa.Column('price', sa.BigInteger(), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='active', nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("event_type IN ('regular','gto')", name='ck_product_event'),
    sa.CheckConstraint("status IN ('active','inactive')", name='ck_product_status'),
    sa.CheckConstraint('price >= 0', name='ck_product_price'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('code')
    )
    op.create_table('wallets',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('cash_balance', sa.BigInteger(), server_default='0', nullable=False),
    sa.Column('bonus_balance', sa.BigInteger(), server_default='0', nullable=False),
    sa.Column('version', sa.Integer(), server_default='0', nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint('cash_balance >= 0 AND bonus_balance >= 0', name='ck_wallet_nonnegative'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id')
    )
    op.create_table('user_coupons',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('coupon_type', sa.String(length=40), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('applicable_event_type', sa.String(length=20), nullable=False),
    sa.Column('discount_type', sa.String(length=30), server_default='fixed_pay_price', nullable=False),
    sa.Column('fixed_pay_price', sa.BigInteger(), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='unused', nullable=False),
    sa.Column('source_type', sa.String(length=40), nullable=False),
    sa.Column('source_id', sa.String(length=80), nullable=True),
    sa.Column('legacy_reward_id', sa.Integer(), nullable=True),
    sa.Column('issued_by', sa.Integer(), nullable=True),
    sa.Column('issued_at', sa.DateTime(), nullable=False),
    sa.Column('used_at', sa.DateTime(), nullable=True),
    sa.Column('expired_at', sa.DateTime(), nullable=True),
    sa.Column('cancelled_at', sa.DateTime(), nullable=True),
    sa.Column('cancelled_by', sa.Integer(), nullable=True),
    sa.Column('cancellation_reason', sa.String(length=500), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("applicable_event_type IN ('regular','gto')", name='ck_coupon_event'),
    sa.CheckConstraint("discount_type = 'fixed_pay_price'", name='ck_coupon_discount'),
    sa.CheckConstraint("status IN ('unused','locked','used','expired','cancelled')", name='ck_coupon_status'),
    sa.CheckConstraint('fixed_pay_price >= 0', name='ck_coupon_price'),
    sa.ForeignKeyConstraint(['cancelled_by'], ['admins.id'], ),
    sa.ForeignKeyConstraint(['issued_by'], ['admins.id'], ),
    sa.ForeignKeyConstraint(['legacy_reward_id'], ['rewards.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('legacy_reward_id'),
    sa.UniqueConstraint('source_type', 'source_id', name='uq_coupon_source')
    )
    op.create_index(op.f('ix_user_coupons_status'), 'user_coupons', ['status'], unique=False)
    op.create_index(op.f('ix_user_coupons_user_id'), 'user_coupons', ['user_id'], unique=False)
    op.create_table('orders',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('order_no', sa.String(length=40), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('request_id', sa.String(length=80), nullable=False),
    sa.Column('order_type', sa.String(length=20), nullable=False),
    sa.Column('product_id', sa.Integer(), nullable=True),
    sa.Column('recharge_plan_id', sa.Integer(), nullable=True),
    sa.Column('product_name', sa.String(length=100), nullable=False),
    sa.Column('original_amount', sa.BigInteger(), nullable=False),
    sa.Column('discount_amount', sa.BigInteger(), server_default='0', nullable=False),
    sa.Column('pay_amount', sa.BigInteger(), nullable=False),
    sa.Column('bonus_amount', sa.BigInteger(), server_default='0', nullable=False),
    sa.Column('cash_paid', sa.BigInteger(), server_default='0', nullable=False),
    sa.Column('bonus_paid', sa.BigInteger(), server_default='0', nullable=False),
    sa.Column('coupon_id', sa.Integer(), nullable=True),
    sa.Column('payment_method', sa.String(length=20), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='pending', nullable=False),
    sa.Column('wechat_transaction_id', sa.String(length=64), nullable=True),
    sa.Column('prepay_id', sa.String(length=128), nullable=True),
    sa.Column('expires_at', sa.DateTime(), nullable=True),
    sa.Column('paid_at', sa.DateTime(), nullable=True),
    sa.Column('cancelled_at', sa.DateTime(), nullable=True),
    sa.Column('refunded_at', sa.DateTime(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("(order_type = 'ticket' AND product_id IS NOT NULL AND recharge_plan_id IS NULL) OR (order_type = 'recharge' AND recharge_plan_id IS NOT NULL AND product_id IS NULL AND coupon_id IS NULL AND payment_method = 'wechat')", name='ck_order_target'),
    sa.CheckConstraint("order_type IN ('ticket','recharge')", name='ck_order_type'),
    sa.CheckConstraint("payment_method IN ('balance','wechat')", name='ck_order_payment'),
    sa.CheckConstraint("status IN ('pending','paid','cancelled','expired','refunding','refunded')", name='ck_order_status'),
    sa.CheckConstraint('bonus_amount >= 0 AND cash_paid >= 0 AND bonus_paid >= 0', name='ck_order_parts'),
    sa.CheckConstraint('original_amount >= 0 AND discount_amount >= 0 AND pay_amount >= 0 AND original_amount = discount_amount + pay_amount', name='ck_order_amounts'),
    sa.ForeignKeyConstraint(['coupon_id'], ['user_coupons.id'], ),
    sa.ForeignKeyConstraint(['product_id'], ['ticket_products.id'], ),
    sa.ForeignKeyConstraint(['recharge_plan_id'], ['recharge_plans.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('order_no'),
    sa.UniqueConstraint('user_id', 'request_id', name='uq_order_request'),
    sa.UniqueConstraint('wechat_transaction_id')
    )
    op.create_index(op.f('ix_orders_coupon_id'), 'orders', ['coupon_id'], unique=False)
    op.create_index(op.f('ix_orders_expires_at'), 'orders', ['expires_at'], unique=False)
    op.create_index(op.f('ix_orders_status'), 'orders', ['status'], unique=False)
    op.create_index(op.f('ix_orders_user_id'), 'orders', ['user_id'], unique=False)
    op.create_table('refunds',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('refund_no', sa.String(length=40), nullable=False),
    sa.Column('order_id', sa.Integer(), nullable=False),
    sa.Column('request_id', sa.String(length=80), nullable=False),
    sa.Column('amount', sa.BigInteger(), nullable=False),
    sa.Column('cash_amount', sa.BigInteger(), nullable=False),
    sa.Column('bonus_amount', sa.BigInteger(), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='pending', nullable=False),
    sa.Column('reason', sa.String(length=500), nullable=False),
    sa.Column('operated_by', sa.Integer(), nullable=False),
    sa.Column('wechat_refund_id', sa.String(length=64), nullable=True),
    sa.Column('completed_at', sa.DateTime(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("status IN ('pending','processing','succeeded','failed','cancelled')", name='ck_refund_status'),
    sa.CheckConstraint('amount > 0 AND cash_amount >= 0 AND bonus_amount >= 0 AND amount = cash_amount + bonus_amount', name='ck_refund_amounts'),
    sa.ForeignKeyConstraint(['operated_by'], ['admins.id'], ),
    sa.ForeignKeyConstraint(['order_id'], ['orders.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('refund_no'),
    sa.UniqueConstraint('request_id'),
    sa.UniqueConstraint('wechat_refund_id')
    )
    op.create_index(op.f('ix_refunds_order_id'), 'refunds', ['order_id'], unique=False)
    op.create_table('tickets',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('ticket_no', sa.String(length=40), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('order_id', sa.Integer(), nullable=False),
    sa.Column('product_id', sa.Integer(), nullable=False),
    sa.Column('event_type', sa.String(length=20), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='unused', nullable=False),
    sa.Column('redeem_token', sa.String(length=64), nullable=False),
    sa.Column('issued_at', sa.DateTime(), nullable=False),
    sa.Column('expires_at', sa.DateTime(), nullable=True),
    sa.Column('redeemed_at', sa.DateTime(), nullable=True),
    sa.Column('redeemed_by', sa.Integer(), nullable=True),
    sa.Column('cancelled_at', sa.DateTime(), nullable=True),
    sa.Column('cancelled_by', sa.Integer(), nullable=True),
    sa.Column('cancellation_reason', sa.String(length=500), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("event_type IN ('regular','gto')", name='ck_ticket_event'),
    sa.CheckConstraint("status IN ('unused','redeemed','expired','cancelled')", name='ck_ticket_status'),
    sa.ForeignKeyConstraint(['cancelled_by'], ['admins.id'], ),
    sa.ForeignKeyConstraint(['order_id'], ['orders.id'], ),
    sa.ForeignKeyConstraint(['product_id'], ['ticket_products.id'], ),
    sa.ForeignKeyConstraint(['redeemed_by'], ['admins.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('order_id'),
    sa.UniqueConstraint('redeem_token'),
    sa.UniqueConstraint('ticket_no')
    )
    op.create_index(op.f('ix_tickets_status'), 'tickets', ['status'], unique=False)
    op.create_index(op.f('ix_tickets_user_id'), 'tickets', ['user_id'], unique=False)
    op.create_table('wallet_transactions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('type', sa.String(length=30), nullable=False),
    sa.Column('amount', sa.BigInteger(), nullable=False),
    sa.Column('cash_change', sa.BigInteger(), nullable=False),
    sa.Column('bonus_change', sa.BigInteger(), nullable=False),
    sa.Column('cash_balance_after', sa.BigInteger(), nullable=False),
    sa.Column('bonus_balance_after', sa.BigInteger(), nullable=False),
    sa.Column('source_type', sa.String(length=40), nullable=False),
    sa.Column('source_id', sa.String(length=80), nullable=False),
    sa.Column('order_id', sa.Integer(), nullable=True),
    sa.Column('idempotency_key', sa.String(length=100), nullable=False),
    sa.Column('operated_by', sa.Integer(), nullable=True),
    sa.Column('remark', sa.String(length=500), server_default='', nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.CheckConstraint("type IN ('recharge','recharge_bonus','ticket_purchase','refund','manual_adjust')", name='ck_wallet_transaction_type'),
    sa.CheckConstraint('amount = cash_change + bonus_change', name='ck_wallet_transaction_amount'),
    sa.CheckConstraint('cash_balance_after >= 0 AND bonus_balance_after >= 0', name='ck_wallet_transaction_balances'),
    sa.ForeignKeyConstraint(['operated_by'], ['admins.id'], ),
    sa.ForeignKeyConstraint(['order_id'], ['orders.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'idempotency_key', name='uq_wallet_transaction_request')
    )
    op.create_index(op.f('ix_wallet_transactions_order_id'), 'wallet_transactions', ['order_id'], unique=False)
    op.create_index(op.f('ix_wallet_transactions_user_id'), 'wallet_transactions', ['user_id'], unique=False)
    seed_catalog()

def downgrade():
    op.drop_index(op.f('ix_wallet_transactions_user_id'), table_name='wallet_transactions')
    op.drop_index(op.f('ix_wallet_transactions_order_id'), table_name='wallet_transactions')
    op.drop_table('wallet_transactions')
    op.drop_index(op.f('ix_tickets_user_id'), table_name='tickets')
    op.drop_index(op.f('ix_tickets_status'), table_name='tickets')
    op.drop_table('tickets')
    op.drop_index(op.f('ix_refunds_order_id'), table_name='refunds')
    op.drop_table('refunds')
    op.drop_index(op.f('ix_orders_user_id'), table_name='orders')
    op.drop_index(op.f('ix_orders_status'), table_name='orders')
    op.drop_index(op.f('ix_orders_expires_at'), table_name='orders')
    op.drop_index(op.f('ix_orders_coupon_id'), table_name='orders')
    op.drop_table('orders')
    op.drop_index(op.f('ix_user_coupons_user_id'), table_name='user_coupons')
    op.drop_index(op.f('ix_user_coupons_status'), table_name='user_coupons')
    op.drop_table('user_coupons')
    op.drop_table('wallets')
    op.drop_table('ticket_products')
    op.drop_table('recharge_plans')


def seed_catalog():
    # Only seed V2 catalog rows. Do not create wallets, issue coupons or alter V1.
    from datetime import datetime
    from zoneinfo import ZoneInfo
    timestamp = datetime.now(ZoneInfo('Asia/Shanghai')).replace(tzinfo=None)
    products = sa.table('ticket_products', sa.column('code', sa.String), sa.column('name', sa.String), sa.column('event_type', sa.String), sa.column('price', sa.BigInteger), sa.column('status', sa.String), sa.column('created_at', sa.DateTime), sa.column('updated_at', sa.DateTime))
    op.bulk_insert(products, [dict(code=code, name=name, event_type=event, price=price, status='active', created_at=timestamp, updated_at=timestamp) for code, name, event, price in [('REGULAR_TICKET', '常规赛门票', 'regular', 3680), ('GTO_TICKET', 'GTO赛事门票', 'gto', 7800)]])
    plans = sa.table('recharge_plans', sa.column('code', sa.String), sa.column('name', sa.String), sa.column('pay_amount', sa.BigInteger), sa.column('bonus_amount', sa.BigInteger), sa.column('status', sa.String), sa.column('sort', sa.Integer), sa.column('created_at', sa.DateTime), sa.column('updated_at', sa.DateTime))
    op.bulk_insert(plans, [dict(code=code, name=name, pay_amount=pay, bonus_amount=bonus, status='active', sort=sort, created_at=timestamp, updated_at=timestamp) for code, name, pay, bonus, sort in [('RECHARGE_500', '500送100', 50000, 10000, 1), ('RECHARGE_1000', '1000送300', 100000, 30000, 2)]])
