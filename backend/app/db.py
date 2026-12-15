import secrets
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from sqlalchemy import (
    create_engine,
    BigInteger,
    CheckConstraint,
    String,
    Integer,
    DateTime,
    Date,
    ForeignKey,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "mysql+pymysql://nuts:nuts@localhost:3306/nuts"
    jwt_secret: str
    admin_username: str = "admin"
    admin_password: str
    wechat_app_id: str = ""
    wechat_app_secret: str = ""
    wechat_pay_enabled: bool = False
    wechat_mch_id: str = ""
    wechat_mch_serial_no: str = ""
    wechat_private_key_path: str = ""
    wechat_api_v3_key: str = ""
    wechat_pay_notify_url: str = ""
    wechat_pay_public_key_id: str = ""
    wechat_pay_public_key_path: str = ""
    cors_origins: str = "http://localhost:3000"
    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
engine = create_engine(settings.database_url, pool_pre_ping=True)
Session = sessionmaker(engine)


class Base(DeclarativeBase):
    pass


def now():
    return datetime.now(ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)


def business_today():
    return now().date()


class Admin(Base):
    __tablename__ = "admins"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_code: Mapped[str] = mapped_column(String(32), unique=True)
    nickname: Mapped[str] = mapped_column(String(80))
    staff_note: Mapped[str | None] = mapped_column(String(200))
    avatar_url: Mapped[str | None] = mapped_column(String(255))
    profile_consented_at: Mapped[datetime | None] = mapped_column(DateTime)
    openid: Mapped[str | None] = mapped_column(String(128), unique=True)
    admin_id: Mapped[int | None] = mapped_column(ForeignKey("admins.id"), unique=True)
    admin_granted_by: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    admin_changed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Competition(Base):
    __tablename__ = "competitions"
    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[str] = mapped_column(String(64), unique=True)
    request_payload: Mapped[str] = mapped_column(String(2000))
    type: Mapped[str] = mapped_column(String(20))
    date: Mapped[datetime] = mapped_column(Date)
    month_key: Mapped[str] = mapped_column(String(7), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("admins.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Result(Base):
    __tablename__ = "competition_results"
    __table_args__ = (UniqueConstraint("competition_id", "result_type"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    competition_id: Mapped[int] = mapped_column(ForeignKey("competitions.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    result_type: Mapped[str] = mapped_column(String(20))
    points: Mapped[int]
    reward_choice: Mapped[str | None] = mapped_column(String(20))


class MatchSession(Base):
    __tablename__ = "match_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    type: Mapped[str] = mapped_column(String(20))
    starts_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    capacity: Mapped[int]
    status: Mapped[str] = mapped_column(String(20), default="open")
    created_by: Mapped[int] = mapped_column(ForeignKey("admins.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    competition_id: Mapped[int | None] = mapped_column(
        ForeignKey("competitions.id"), unique=True
    )


class Enrollment(Base):
    __tablename__ = "session_enrollments"
    __table_args__ = (
        UniqueConstraint("session_id", "user_id", name="uq_session_user"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("match_sessions.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(20), default="joined")
    joined_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime)
    checked_in_by: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))


class PointLog(Base):
    __tablename__ = "point_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    competition_id: Mapped[int | None] = mapped_column(ForeignKey("competitions.id"))
    month_key: Mapped[str] = mapped_column(String(7), index=True)
    points_change: Mapped[int]
    source_type: Mapped[str] = mapped_column(String(40))
    remark: Mapped[str] = mapped_column(String(500), default="")
    operator_id: Mapped[int] = mapped_column(ForeignKey("admins.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Reward(Base):
    __tablename__ = "rewards"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    competition_id: Mapped[int | None] = mapped_column(ForeignKey("competitions.id"))
    reward_type: Mapped[str] = mapped_column(String(40))
    reward_name: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    redeem_code: Mapped[str] = mapped_column(String(12), unique=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    redeemed_at: Mapped[datetime | None] = mapped_column(DateTime)
    redeemed_by: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime)
    cancelled_by: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    cancellation_reason: Mapped[str | None] = mapped_column(String(500))
    operated_by: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    remark: Mapped[str] = mapped_column(String(500), default="")
    stock_reserved: Mapped[bool] = mapped_column(default=False, server_default="0")


class Prize(Base):
    __tablename__ = "prizes"
    code: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    enabled: Mapped[bool] = mapped_column(default=True)
    stock: Mapped[int | None]
    version: Mapped[int] = mapped_column(default=0)
    exchange_points: Mapped[int | None] = mapped_column(Integer)
    deleted: Mapped[bool] = mapped_column(default=False, server_default="0")


class PrizeRule(Base):
    __tablename__ = "prize_rules"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    prize_code: Mapped[str] = mapped_column(ForeignKey("prizes.code"))
    quantity: Mapped[int]


class InventoryLog(Base):
    __tablename__ = "inventory_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    prize_code: Mapped[str] = mapped_column(ForeignKey("prizes.code"), index=True)
    change: Mapped[int | None]
    balance: Mapped[int | None]
    reason: Mapped[str] = mapped_column(String(500))
    reward_id: Mapped[int | None] = mapped_column(ForeignKey("rewards.id"))
    operator_id: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ExchangeOrder(Base):
    __tablename__ = "exchange_orders"
    __table_args__ = (UniqueConstraint("user_id", "request_id", name="uq_exchange_request"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    request_id: Mapped[str] = mapped_column(String(80))
    prize_code: Mapped[str] = mapped_column(ForeignKey("prizes.code"))
    reward_id: Mapped[int] = mapped_column(ForeignKey("rewards.id"), unique=True)
    points: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime)


class Config(Base):
    __tablename__ = "config"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(String(100))


class SpecialAward(Base):
    __tablename__ = "special_awards"
    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[str] = mapped_column(String(64), unique=True)
    request_payload: Mapped[str] = mapped_column(String(2000))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    date: Mapped[datetime] = mapped_column(Date)
    quantity: Mapped[int]
    created_by: Mapped[int] = mapped_column(ForeignKey("admins.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


# V2 commerce: additive persistence models, no transaction APIs enabled yet.
# All V2 monetary values use integer cents; V1 rewards remain intact.


def order_number():
    # WeChat out_trade_no allows at most 32 characters; retain 128 random bits.
    return secrets.token_hex(16).upper()


def ticket_number():
    return 'T' + secrets.token_hex(16).upper()


def redeem_token():
    return secrets.token_urlsafe(32)


class Wallet(Base):
    __tablename__ = 'wallets'
    __table_args__ = (CheckConstraint('cash_balance >= 0 AND bonus_balance >= 0', name='ck_wallet_nonnegative'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), unique=True)
    cash_balance: Mapped[int] = mapped_column(BigInteger, default=0, server_default='0')
    bonus_balance: Mapped[int] = mapped_column(BigInteger, default=0, server_default='0')
    version: Mapped[int] = mapped_column(default=0, server_default='0')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class TicketProduct(Base):
    __tablename__ = 'ticket_products'
    __table_args__ = (CheckConstraint('price >= 0', name='ck_product_price'), CheckConstraint("event_type IN ('regular','gto')", name='ck_product_event'), CheckConstraint("status IN ('active','inactive')", name='ck_product_status'))
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    event_type: Mapped[str] = mapped_column(String(20))
    price: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(20), default='active', server_default='active')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class RechargePlan(Base):
    __tablename__ = 'recharge_plans'
    __table_args__ = (CheckConstraint('pay_amount > 0 AND bonus_amount >= 0', name='ck_plan_amounts'), CheckConstraint("status IN ('active','inactive')", name='ck_plan_status'))
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    pay_amount: Mapped[int] = mapped_column(BigInteger)
    bonus_amount: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(20), default='active', server_default='active')
    sort: Mapped[int] = mapped_column(Integer, default=0, server_default='0')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class UserCoupon(Base):
    __tablename__ = 'user_coupons'
    __table_args__ = (CheckConstraint('fixed_pay_price >= 0', name='ck_coupon_price'), CheckConstraint("discount_type = 'fixed_pay_price'", name='ck_coupon_discount'), CheckConstraint("applicable_event_type IN ('regular','gto')", name='ck_coupon_event'), CheckConstraint("status IN ('unused','locked','used','expired','cancelled')", name='ck_coupon_status'), UniqueConstraint('source_type', 'source_id', name='uq_coupon_source'))
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    coupon_type: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(100))
    applicable_event_type: Mapped[str] = mapped_column(String(20))
    discount_type: Mapped[str] = mapped_column(String(30), default='fixed_pay_price', server_default='fixed_pay_price')
    fixed_pay_price: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(20), default='unused', server_default='unused', index=True)
    source_type: Mapped[str] = mapped_column(String(40))
    source_id: Mapped[str | None] = mapped_column(String(80))
    legacy_reward_id: Mapped[int | None] = mapped_column(ForeignKey('rewards.id'), unique=True)
    remark: Mapped[str] = mapped_column(String(500), default='', server_default='')
    issued_by: Mapped[int | None] = mapped_column(ForeignKey('admins.id'))
    issued_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    used_at: Mapped[datetime | None] = mapped_column(DateTime)
    expired_at: Mapped[datetime | None] = mapped_column(DateTime)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime)
    cancelled_by: Mapped[int | None] = mapped_column(ForeignKey('admins.id'))
    cancellation_reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class Order(Base):
    __tablename__ = 'orders'
    __table_args__ = (
        UniqueConstraint('user_id', 'request_id', name='uq_order_request'),
        CheckConstraint("order_type IN ('ticket','recharge')", name='ck_order_type'),
        CheckConstraint("payment_method IN ('balance','wechat')", name='ck_order_payment'),
        CheckConstraint("status IN ('pending','paid','cancelled','expired','refunding','refunded')", name='ck_order_status'),
        CheckConstraint('original_amount >= 0 AND discount_amount >= 0 AND pay_amount >= 0 AND original_amount = discount_amount + pay_amount', name='ck_order_amounts'),
        CheckConstraint('bonus_amount >= 0 AND cash_paid >= 0 AND bonus_paid >= 0', name='ck_order_parts'),
        CheckConstraint("(order_type = 'ticket' AND product_id IS NOT NULL AND recharge_plan_id IS NULL) OR (order_type = 'recharge' AND recharge_plan_id IS NOT NULL AND product_id IS NULL AND coupon_id IS NULL AND payment_method = 'wechat')", name='ck_order_target'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    order_no: Mapped[str] = mapped_column(String(40), unique=True, default=order_number)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    request_id: Mapped[str] = mapped_column(String(80))
    order_type: Mapped[str] = mapped_column(String(20))
    product_id: Mapped[int | None] = mapped_column(ForeignKey('ticket_products.id'))
    recharge_plan_id: Mapped[int | None] = mapped_column(ForeignKey('recharge_plans.id'))
    product_name: Mapped[str] = mapped_column(String(100))
    original_amount: Mapped[int] = mapped_column(BigInteger)
    discount_amount: Mapped[int] = mapped_column(BigInteger, default=0, server_default='0')
    pay_amount: Mapped[int] = mapped_column(BigInteger)
    bonus_amount: Mapped[int] = mapped_column(BigInteger, default=0, server_default='0')
    cash_paid: Mapped[int] = mapped_column(BigInteger, default=0, server_default='0')
    bonus_paid: Mapped[int] = mapped_column(BigInteger, default=0, server_default='0')
    coupon_id: Mapped[int | None] = mapped_column(ForeignKey('user_coupons.id'), index=True)
    payment_method: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default='pending', server_default='pending', index=True)
    wechat_transaction_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    prepay_id: Mapped[str | None] = mapped_column(String(128))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime)
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class WalletTransaction(Base):
    __tablename__ = 'wallet_transactions'
    __table_args__ = (UniqueConstraint('user_id', 'idempotency_key', name='uq_wallet_transaction_request'), CheckConstraint('amount = cash_change + bonus_change', name='ck_wallet_transaction_amount'), CheckConstraint('cash_balance_after >= 0 AND bonus_balance_after >= 0', name='ck_wallet_transaction_balances'), CheckConstraint("type IN ('recharge','recharge_bonus','ticket_purchase','refund','manual_adjust')", name='ck_wallet_transaction_type'))
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    type: Mapped[str] = mapped_column(String(30))
    amount: Mapped[int] = mapped_column(BigInteger)
    cash_change: Mapped[int] = mapped_column(BigInteger)
    bonus_change: Mapped[int] = mapped_column(BigInteger)
    cash_balance_after: Mapped[int] = mapped_column(BigInteger)
    bonus_balance_after: Mapped[int] = mapped_column(BigInteger)
    source_type: Mapped[str] = mapped_column(String(40))
    source_id: Mapped[str] = mapped_column(String(80))
    order_id: Mapped[int | None] = mapped_column(ForeignKey('orders.id'), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(100))
    operated_by: Mapped[int | None] = mapped_column(ForeignKey('admins.id'))
    remark: Mapped[str] = mapped_column(String(500), default='', server_default='')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Ticket(Base):
    __tablename__ = 'tickets'
    __table_args__ = (CheckConstraint("event_type IN ('regular','gto')", name='ck_ticket_event'), CheckConstraint("status IN ('unused','redeemed','expired','cancelled')", name='ck_ticket_status'))
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_no: Mapped[str] = mapped_column(String(40), unique=True, default=ticket_number)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey('orders.id'), unique=True)
    product_id: Mapped[int] = mapped_column(ForeignKey('ticket_products.id'))
    event_type: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default='unused', server_default='unused', index=True)
    redeem_token: Mapped[str] = mapped_column(String(64), unique=True, default=redeem_token)
    issued_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    redeemed_at: Mapped[datetime | None] = mapped_column(DateTime)
    redeemed_by: Mapped[int | None] = mapped_column(ForeignKey('admins.id'))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime)
    cancelled_by: Mapped[int | None] = mapped_column(ForeignKey('admins.id'))
    cancellation_reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class Refund(Base):
    """Reserved audit structure; eligibility and refund policies are not invented here."""
    __tablename__ = 'refunds'
    __table_args__ = (CheckConstraint('amount > 0 AND cash_amount >= 0 AND bonus_amount >= 0 AND amount = cash_amount + bonus_amount', name='ck_refund_amounts'), CheckConstraint("status IN ('pending','processing','succeeded','failed','cancelled')", name='ck_refund_status'))
    id: Mapped[int] = mapped_column(primary_key=True)
    refund_no: Mapped[str] = mapped_column(String(40), unique=True, default=order_number)
    order_id: Mapped[int] = mapped_column(ForeignKey('orders.id'), index=True)
    request_id: Mapped[str] = mapped_column(String(80), unique=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    cash_amount: Mapped[int] = mapped_column(BigInteger)
    bonus_amount: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(20), default='pending', server_default='pending')
    reason: Mapped[str] = mapped_column(String(500))
    operated_by: Mapped[int] = mapped_column(ForeignKey('admins.id'))
    wechat_refund_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)
