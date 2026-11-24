"""Wallet mutations share the member lock with V1 and never commit internally."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StrictInt
from sqlalchemy import select
from .db import User, Wallet, WalletTransaction, RechargePlan, now
from .main import session, admin
from .mini import player

router = APIRouter(tags=['余额'])
MAX_CENTS = 9_000_000_000_000_000


class WalletService:
    @staticmethod
    def lock(db, user_id):
        # Lock the existing member first: safely serializes first-wallet creation too.
        member = db.scalar(select(User).where(User.id == user_id).with_for_update().execution_options(populate_existing=True))
        if not member:
            raise HTTPException(404, '会员不存在')
        wallet = db.scalar(select(Wallet).where(Wallet.user_id == user_id).with_for_update().execution_options(populate_existing=True))
        if wallet is None:
            wallet = Wallet(user_id=user_id, cash_balance=0, bonus_balance=0, version=0)
            db.add(wallet)
            db.flush()
        return wallet

    @staticmethod
    def change(db, user_id, *, cash_change, bonus_change, kind, key, source_type, source_id,
               remark='', operated_by=None, order_id=None):
        if type(cash_change) is not int or type(bonus_change) is not int:
            raise HTTPException(422, '金额须为整数分')
        wallet = WalletService.lock(db, user_id)
        previous = db.scalar(select(WalletTransaction).where(
            WalletTransaction.user_id == user_id,
            WalletTransaction.idempotency_key == key).with_for_update().execution_options(populate_existing=True))
        if previous:
            expected = (kind, cash_change, bonus_change, source_type, str(source_id), remark, operated_by, order_id)
            actual = (previous.type, previous.cash_change, previous.bonus_change, previous.source_type,
                      previous.source_id, previous.remark, previous.operated_by, previous.order_id)
            if actual != expected:
                raise HTTPException(409, '同一请求标识不能用于不同余额变动')
            return previous
        cash, bonus = wallet.cash_balance + cash_change, wallet.bonus_balance + bonus_change
        if min(cash, bonus) < 0:
            raise HTTPException(409, '余额不足，未扣款')
        if max(cash, bonus, cash+bonus, abs(cash_change), abs(bonus_change), abs(cash_change+bonus_change)) > MAX_CENTS:
            raise HTTPException(422, '金额超出允许范围')
        wallet.cash_balance, wallet.bonus_balance = cash, bonus
        wallet.version += 1
        wallet.updated_at = now()
        transaction = WalletTransaction(user_id=user_id, type=kind, amount=cash_change+bonus_change,
            cash_change=cash_change, bonus_change=bonus_change, cash_balance_after=cash,
            bonus_balance_after=bonus, source_type=source_type, source_id=str(source_id),
            order_id=order_id, idempotency_key=key, operated_by=operated_by, remark=remark)
        db.add(transaction)
        db.flush()
        return transaction

    @staticmethod
    def spend(db, user_id, amount, *, order_id, key):
        if type(amount) is not int or amount < 0:
            raise HTTPException(422, '金额须为非负整数分')
        wallet = WalletService.lock(db, user_id)
        previous = db.scalar(select(WalletTransaction).where(WalletTransaction.user_id == user_id,
            WalletTransaction.idempotency_key == key).with_for_update().execution_options(populate_existing=True))
        if previous:
            if previous.type != 'ticket_purchase' or previous.order_id != order_id or previous.amount != -amount:
                raise HTTPException(409, '重复支付参数不一致')
            return previous
        bonus = min(amount, wallet.bonus_balance)
        return WalletService.change(db, user_id, cash_change=-(amount-bonus), bonus_change=-bonus,
            kind='ticket_purchase', key=key, source_type='order', source_id=order_id, order_id=order_id)


def wallet_json(db, user_id):
    if not db.get(User, user_id):
        raise HTTPException(404, '会员不存在')
    wallet = db.scalar(select(Wallet).where(Wallet.user_id == user_id))
    cash, bonus = (wallet.cash_balance, wallet.bonus_balance) if wallet else (0, 0)
    return dict(user_id=user_id, cash_balance=cash, bonus_balance=bonus, total_balance=cash+bonus)


def transactions_json(db, user_id, before=None, limit=50):
    query = select(WalletTransaction).where(WalletTransaction.user_id == user_id)
    if before:
        query = query.where(WalletTransaction.id < before)
    rows = db.scalars(query.order_by(WalletTransaction.id.desc()).limit(limit+1)).all()
    return {'items': [{c.name: getattr(t, c.name) for c in WalletTransaction.__table__.columns}
                      for t in rows[:limit]], 'next_cursor': rows[limit-1].id if len(rows)>limit else None}


@router.get('/mini/wallet')
def member_wallet(db=Depends(session), user=Depends(player)):
    return wallet_json(db, user.id)


@router.get('/mini/wallet/transactions')
def member_transactions(before: int | None = Query(None, ge=1), limit: int = Query(50, ge=1, le=100), db=Depends(session), user=Depends(player)):
    return transactions_json(db, user.id, before, limit)


@router.get('/mini/recharge-plans')
def recharge_plans(db=Depends(session), user=Depends(player)):
    return [{c.name: getattr(p, c.name) for c in RechargePlan.__table__.columns}
        for p in db.scalars(select(RechargePlan).where(RechargePlan.status == 'active').order_by(RechargePlan.sort, RechargePlan.id)).all()]


@router.get('/users/{uid}/wallet')
def admin_wallet(uid: int, db=Depends(session), a=Depends(admin)):
    return wallet_json(db, uid)


@router.get('/users/{uid}/wallet/transactions')
def admin_transactions(uid: int, before: int | None = Query(None, ge=1), limit: int = Query(50, ge=1, le=100), db=Depends(session), a=Depends(admin)):
    if not db.get(User, uid):
        raise HTTPException(404, '会员不存在')
    return transactions_json(db, uid, before, limit)


class Adjustment(BaseModel):
    cash_change: StrictInt = Field(default=0, ge=-MAX_CENTS, le=MAX_CENTS)
    bonus_change: StrictInt = Field(default=0, ge=-MAX_CENTS, le=MAX_CENTS)
    reason: str = Field(min_length=1, max_length=500)
    request_id: str = Field(min_length=1, max_length=80, pattern=r'^[A-Za-z0-9_-]+$')


@router.post('/users/{uid}/wallet/adjust')
def adjust_wallet(uid: int, body: Adjustment, db=Depends(session), a=Depends(admin)):
    if not body.reason.strip() or not (body.cash_change or body.bonus_change):
        raise HTTPException(422, '请填写非零调整金额和原因')
    transaction = WalletService.change(db, uid, cash_change=body.cash_change, bonus_change=body.bonus_change,
        kind='manual_adjust', key='adjust:'+body.request_id, source_type='manual_adjust',
        source_id=body.request_id, remark=body.reason.strip(), operated_by=a.id)
    db.commit()
    return {'transaction_id': transaction.id, **wallet_json(db, uid)}
