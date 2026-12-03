"""V2 catalog, coupon and order domain services. Caller owns the transaction."""
from datetime import timedelta
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StrictInt
from sqlalchemy import select, or_, case
from sqlalchemy.exc import IntegrityError
from .db import User, Reward, UserCoupon, TicketProduct, RechargePlan, Order, Ticket, now
from .wechat_pay import WechatPay
from .wallets import WalletService
from .main import session, admin
from .mini import player

router = APIRouter(tags=['V2 交易'])
ORDER_TTL_MINUTES = 15


def record(row):
    return {c.name: getattr(row, c.name) for c in row.__table__.columns}


def lock_member(db, uid):
    if not db.scalar(select(User).where(User.id == uid).with_for_update().execution_options(populate_existing=True)):
        raise HTTPException(404, '会员不存在')


class CouponService:
    @staticmethod
    def import_rewards(db, uid):
        lock_member(db, uid)
        rewards = db.scalars(select(Reward).where(Reward.user_id == uid, Reward.status == 'pending', Reward.reward_type.in_(COUPON_RULES)).order_by(Reward.id).with_for_update()).all()
        for reward in rewards:
            if db.scalar(select(UserCoupon.id).where(UserCoupon.legacy_reward_id == reward.id)):
                continue
            name, event, price = COUPON_RULES[reward.reward_type]
            db.add(UserCoupon(user_id=uid, coupon_type=reward.reward_type, name=name,
                applicable_event_type=event, fixed_pay_price=price, source_type='reward',
                source_id=str(reward.id), legacy_reward_id=reward.id, issued_at=reward.issued_at,
                remark='赛事奖励兑换优惠'))
        db.flush()

    @staticmethod
    def status_expression(at):
        return case(
            ((UserCoupon.status == 'unused') & (UserCoupon.expired_at <= at), 'expired'),
            else_=UserCoupon.status,
        )

    @staticmethod
    def serialize(coupon, at):
        data = record(coupon)
        if coupon.status == 'unused' and coupon.expired_at and coupon.expired_at <= at:
            data['status'] = 'expired'
        return data

    @staticmethod
    def available(db, uid, event):
        return db.scalars(select(UserCoupon).where(UserCoupon.user_id == uid,
            UserCoupon.status == 'unused', UserCoupon.applicable_event_type == event,
            or_(UserCoupon.expired_at.is_(None), UserCoupon.expired_at > now()))
            .order_by(UserCoupon.fixed_pay_price, UserCoupon.issued_at, UserCoupon.id).with_for_update().execution_options(populate_existing=True)).all()

    @staticmethod
    def quote(db, uid, product_id):
        CouponService.import_rewards(db, uid)
        product = db.scalar(select(TicketProduct).where(TicketProduct.id == product_id).with_for_update().execution_options(populate_existing=True))
        if not product or product.status != 'active':
            raise HTTPException(404, '商品不存在或已停用')
        coupons = [c for c in CouponService.available(db, uid, product.event_type) if c.fixed_pay_price < product.price]
        coupon = coupons[0] if coupons else None
        amount = coupon.fixed_pay_price if coupon else product.price
        return dict(product=record(product), coupons=[record(c) for c in coupons],
            coupon_id=coupon.id if coupon else None, original_amount=product.price,
            discount_amount=product.price-amount, pay_amount=amount)


class OrderService:
    transitions = {'pending': {'paid','cancelled','expired'}, 'paid': {'refunding'}, 'refunding': {'refunded'}}

    @staticmethod
    def transition(order, target):
        if target not in OrderService.transitions.get(order.status, set()):
            raise HTTPException(409, '订单状态不允许此操作')
        order.status = target
        order.updated_at = now()
        if target in {'paid','cancelled','refunded'}:
            setattr(order, target+'_at', now())

    @staticmethod
    def get_locked(db, uid, order_no):
        lock_member(db, uid)
        order = db.scalar(select(Order).where(Order.order_no == order_no, Order.user_id == uid).with_for_update().execution_options(populate_existing=True))
        if not order:
            raise HTTPException(404, '订单不存在')
        return order

    @staticmethod
    def create(db, uid, *, request_id, product_id=None, recharge_plan_id=None, payment_method='balance'):
        lock_member(db, uid)
        previous = db.scalar(select(Order).where(Order.user_id == uid, Order.request_id == request_id).with_for_update().execution_options(populate_existing=True))
        if previous:
            if (previous.product_id, previous.recharge_plan_id, previous.payment_method) != (product_id, recharge_plan_id, payment_method):
                raise HTTPException(409, '同一请求标识不能用于不同订单')
            return previous
        if (product_id is None) == (recharge_plan_id is None):
            raise HTTPException(422, '请选择门票商品或充值档位之一')
        if payment_method not in {'balance','wechat'}:
            raise HTTPException(422, '支付方式无效')
        if payment_method == 'wechat':
            WechatPay().require_enabled()
        if recharge_plan_id:
            if payment_method != 'wechat':
                raise HTTPException(422, '充值必须使用微信支付')
            plan = db.scalar(select(RechargePlan).where(RechargePlan.id == recharge_plan_id).with_for_update().execution_options(populate_existing=True))
            if not plan or plan.status != 'active':
                raise HTTPException(404, '充值档位不存在或已停用')
            order = Order(user_id=uid,request_id=request_id,order_type='recharge',recharge_plan_id=plan.id,
                product_name=plan.name,original_amount=plan.pay_amount,pay_amount=plan.pay_amount,
                bonus_amount=plan.bonus_amount,payment_method='wechat',expires_at=now()+timedelta(minutes=ORDER_TTL_MINUTES))
            db.add(order);db.flush()
            return order
        quote = CouponService.quote(db, uid, product_id)
        coupon = db.scalar(select(UserCoupon).where(UserCoupon.id == quote['coupon_id']).with_for_update().execution_options(populate_existing=True)) if quote['coupon_id'] else None
        if coupon:
            if coupon.status != 'unused':
                raise HTTPException(409, '优惠券状态已变化，请重新确认')
            coupon.status = 'locked'
        order = Order(user_id=uid, request_id=request_id, order_type='ticket',product_id=product_id,
            product_name=quote['product']['name'],original_amount=quote['original_amount'],
            discount_amount=quote['discount_amount'],pay_amount=quote['pay_amount'],
            coupon_id=coupon.id if coupon else None,payment_method=payment_method,
            expires_at=now()+timedelta(minutes=ORDER_TTL_MINUTES))
        db.add(order);db.flush()
        return order

    @staticmethod
    def release_coupon(db, order):
        if order.coupon_id:
            coupon = db.scalar(select(UserCoupon).where(UserCoupon.id == order.coupon_id).with_for_update().execution_options(populate_existing=True))
            if coupon and coupon.status == 'locked':
                coupon.status = 'expired' if coupon.expired_at and coupon.expired_at <= now() else 'unused'

    @staticmethod
    def cancel(db, uid, order_no, expired=False):
        order = OrderService.get_locked(db, uid, order_no)
        target = 'expired' if expired else 'cancelled'
        if order.status == target:
            return order
        if order.status != 'pending':
            raise HTTPException(409, '订单状态不允许取消')
        if expired and (not order.expires_at or order.expires_at > now()):
            raise HTTPException(409, '订单尚未超时')
        if order.payment_method == 'wechat':
            provider = WechatPay()
            provider.require_configured()
            remote = provider.query(order.order_no)
            if remote is None:
                # A client can receive payment parameters only after prepay_id is committed.
                if order.prepay_id:
                    raise HTTPException(409, '本地已有微信预支付记录，请稍后重试查单')
            else:
                if remote.get('mchid') != provider.config.wechat_mch_id or remote.get('appid') != provider.config.wechat_app_id or remote.get('out_trade_no') != order.order_no:
                    raise HTTPException(502, '微信查单身份不匹配')
                if remote.get('trade_state') == 'SUCCESS':
                    raise HTTPException(409, '微信已支付，正在等待支付通知，请刷新订单')
                if remote.get('trade_state') not in {'NOTPAY','USERPAYING','CLOSED'}:
                    raise HTTPException(409, '微信订单状态暂不允许关闭，请稍后重试')
                if remote.get('trade_state') != 'CLOSED':
                    provider.close(order.order_no)
        OrderService.transition(order, target)
        OrderService.release_coupon(db, order)
        db.flush()
        return order

    @staticmethod
    def balance_pay(db, uid, order_no):
        order = OrderService.get_locked(db, uid, order_no)
        if order.payment_method != 'balance':
            raise HTTPException(409, '该订单不支持余额支付')
        if order.status == 'paid':
            return order
        if order.status != 'pending':
            raise HTTPException(409, '订单已取消或失效')
        if order.expires_at and order.expires_at <= now():
            raise HTTPException(409, '订单已超时，请取消并重新下单')
        if order.order_type != 'ticket':
            raise HTTPException(409, '余额不能用于充值')
        log = WalletService.spend(db, uid, order.pay_amount, order_id=order.id, key='order:'+order.order_no)
        order.cash_paid, order.bonus_paid = -log.cash_change, -log.bonus_change
        OrderService.fulfill(db, order)
        db.flush()
        return order

    @staticmethod
    def fulfill(db, order):
        if order.status == 'paid':
            return
        if order.order_type == 'recharge':
            WalletService.change(db,order.user_id,cash_change=order.pay_amount,bonus_change=0,kind='recharge',
                key='recharge:'+order.order_no,source_type='order',source_id=order.id,order_id=order.id)
            if order.bonus_amount:
                WalletService.change(db,order.user_id,cash_change=0,bonus_change=order.bonus_amount,kind='recharge_bonus',
                    key='bonus:'+order.order_no,source_type='order',source_id=order.id,order_id=order.id)
            OrderService.transition(order,'paid')
            return
        if order.coupon_id:
            coupon = db.scalar(select(UserCoupon).where(UserCoupon.id == order.coupon_id).with_for_update().execution_options(populate_existing=True))
            if not coupon or coupon.user_id != order.user_id or coupon.status != 'locked':
                raise HTTPException(409, '优惠券状态异常，本次交易已回滚')
            coupon.status, coupon.used_at = 'used', now()
            if coupon.legacy_reward_id:
                reward = db.get(Reward, coupon.legacy_reward_id)
                if not reward or reward.status != 'pending':
                    raise HTTPException(409, '关联奖励已使用或撤销')
                reward.status, reward.redeemed_at = 'redeemed', now()
        product = db.get(TicketProduct, order.product_id)
        db.add(Ticket(user_id=order.user_id, order_id=order.id, product_id=order.product_id, event_type=product.event_type))
        OrderService.transition(order, 'paid')


def order_json(db, order):
    result = record(order)
    ticket = db.scalar(select(Ticket).where(Ticket.order_id == order.id))
    result['ticket_id'] = ticket.id if ticket else None
    coupon = db.get(UserCoupon, order.coupon_id) if order.coupon_id else None
    result['coupon_name'] = coupon.name if coupon else None
    return result


@router.get('/mini/products')
def products(db=Depends(session), user=Depends(player)):
    return [record(p) for p in db.scalars(select(TicketProduct).where(TicketProduct.status == 'active').order_by(TicketProduct.id)).all()]


@router.get('/mini/products/{pid}/quote')
def product_quote(pid: int, db=Depends(session), user=Depends(player)):
    result = CouponService.quote(db, user.id, pid)
    db.commit()
    return result


@router.get('/mini/coupons')
def member_coupons(db=Depends(session), user=Depends(player)):
    CouponService.import_rewards(db, user.id)
    db.commit()
    at = now()
    return [CouponService.serialize(c, at) for c in db.scalars(select(UserCoupon).where(UserCoupon.user_id == user.id).order_by(UserCoupon.id.desc())).all()]


class IssueCoupon(BaseModel):
    user_id: StrictInt = Field(gt=0)
    coupon_type: Literal['REGULAR_50_OFF','REGULAR_60_OFF','GTO_50_OFF']
    reason: str = Field(min_length=1, max_length=500)
    request_id: str = Field(min_length=1, max_length=64, pattern=r'^[A-Za-z0-9_-]+$')


COUPON_RULES = {'REGULAR_50_OFF': ('常规赛五折券','regular',2500), 'REGULAR_60_OFF': ('常规赛六折券','regular',3000), 'GTO_50_OFF': ('GTO五折券','gto',3900)}


@router.post('/commerce/coupons')
def issue_coupon(body: IssueCoupon, db=Depends(session), a=Depends(admin)):
    if not body.reason.strip():
        raise HTTPException(422, '请填写发放原因')
    lock_member(db, body.user_id)
    source = body.request_id
    previous = db.scalar(select(UserCoupon).where(UserCoupon.source_type == 'manual',UserCoupon.source_id == source).with_for_update().execution_options(populate_existing=True))
    if previous:
        if previous.user_id != body.user_id or previous.coupon_type != body.coupon_type or previous.remark != body.reason.strip():
            raise HTTPException(409, '重复发放参数不一致')
        return CouponService.serialize(previous, now())
    name,event,price = COUPON_RULES[body.coupon_type]
    coupon = UserCoupon(user_id=body.user_id,coupon_type=body.coupon_type,name=name,applicable_event_type=event,
        fixed_pay_price=price,source_type='manual',source_id=source,issued_by=a.id,remark=body.reason.strip())
    db.add(coupon)
    try:db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,'发放请求已处理或参数冲突，请刷新核实')
    return record(coupon)


class CancelCoupon(BaseModel):
    reason: str = Field(min_length=1,max_length=500)


@router.post('/commerce/coupons/{cid}/cancel')
def cancel_coupon(cid: int, body: CancelCoupon, db=Depends(session), a=Depends(admin)):
    coupon = db.get(UserCoupon, cid)
    if not coupon:
        raise HTTPException(404, '优惠券不存在')
    lock_member(db, coupon.user_id)
    coupon = db.scalar(select(UserCoupon).where(UserCoupon.id == cid).with_for_update().execution_options(populate_existing=True))
    if not body.reason.strip():
        raise HTTPException(422, '请填写撤销原因')
    if CouponService.serialize(coupon, now())['status'] != 'unused':
        raise HTTPException(409, '仅能撤销未使用且未锁定的优惠券')
    if coupon.legacy_reward_id:
        from .main import cancel, Reason
        cancel(coupon.legacy_reward_id, Reason(reason=body.reason), db, a)
        return record(coupon)
    coupon.status,coupon.cancelled_at,coupon.cancelled_by,coupon.cancellation_reason = 'cancelled',now(),a.id,body.reason.strip()
    db.commit()
    return record(coupon)


class CreateOrder(BaseModel):
    model_config = {'extra':'forbid'}
    request_id: str = Field(min_length=1,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')
    product_id: StrictInt | None = Field(default=None,gt=0)
    recharge_plan_id: StrictInt | None = Field(default=None,gt=0)
    payment_method: Literal['balance','wechat']


@router.post('/mini/orders')
def create_order(body: CreateOrder, db=Depends(session), user=Depends(player)):
    order = OrderService.create(db,user.id,**body.model_dump())
    db.commit()
    return order_json(db,order)


@router.get('/mini/orders')
def member_orders(before: int | None = Query(None,ge=1), db=Depends(session), user=Depends(player)):
    query = select(Order).where(Order.user_id == user.id)
    if before: query = query.where(Order.id < before)
    rows = db.scalars(query.order_by(Order.id.desc()).limit(51)).all()
    return dict(items=[order_json(db,o) for o in rows[:50]],next_cursor=rows[49].id if len(rows)>50 else None)


@router.get('/mini/orders/{order_no}')
def member_order(order_no: str, db=Depends(session), user=Depends(player)):
    order = db.scalar(select(Order).where(Order.order_no == order_no,Order.user_id == user.id))
    if not order: raise HTTPException(404,'订单不存在')
    return order_json(db,order)


@router.post('/mini/orders/{order_no}/cancel')
def cancel_order(order_no: str, db=Depends(session), user=Depends(player)):
    order = OrderService.cancel(db,user.id,order_no)
    db.commit()
    return order_json(db,order)


@router.post('/mini/orders/{order_no}/balance-pay')
def balance_pay(order_no: str, db=Depends(session), user=Depends(player)):
    order = OrderService.balance_pay(db,user.id,order_no)
    db.commit()
    return order_json(db,order)
