"""Only a signed, decrypted server notification can settle a WeChat order."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool
from .db import Order, User, now
from .main import session
from .mini import player
from .commerce import OrderService, order_json
from .wechat_pay import WechatPay

router = APIRouter(tags=['微信支付'])


@router.get('/mini/payment-options')
def payment_options(user=Depends(player)):
    return {'wechat_enabled':WechatPay().available(),'balance_enabled':True}


@router.post('/mini/orders/{number}/wechat-prepay')
def prepay(number: str, db=Depends(session), user=Depends(player)):
    provider=WechatPay();provider.require_enabled()
    order=OrderService.get_locked(db,user.id,number)
    if order.payment_method!='wechat' or order.status!='pending':
        raise HTTPException(409,'该订单不可发起微信支付')
    if not order.expires_at or order.expires_at<=now():
        raise HTTPException(409,'订单已超时，请关闭原订单后重新下单')
    if order.pay_amount<=0:
        raise HTTPException(409,'微信支付金额必须大于零')
    # Local pending order already committed by POST /mini/orders. A timeout here
    # never erases that order or frees its coupon; retry the same out_trade_no.
    if not order.prepay_id:
        order.prepay_id=provider.prepay(order,user.openid)
    parameters=provider.parameters(order.prepay_id)
    db.commit()
    return parameters


def settle_notification(db, data):
    provider=WechatPay();config=provider.config
    if data.get('appid')!=config.wechat_app_id or data.get('mchid')!=config.wechat_mch_id or data.get('trade_state')!='SUCCESS':
        raise HTTPException(400,'支付通知商户或状态不匹配')
    number=data.get('out_trade_no')
    if not isinstance(number,str) or not 1<=len(number)<=40:
        raise HTTPException(400,'支付通知订单号无效')
    original=db.scalar(select(Order).where(Order.order_no==number))
    if not original:
        raise HTTPException(404,'支付订单不存在')
    order=OrderService.get_locked(db,original.user_id,number)
    amount=data.get('amount',{})
    payer=data.get('payer',{})
    member=db.get(User,order.user_id)
    transaction=data.get('transaction_id')
    if (order.payment_method!='wechat' or not isinstance(amount,dict)
        or type(amount.get('total')) is not int or amount.get('total')!=order.pay_amount
        or amount.get('currency')!='CNY' or not isinstance(payer,dict) or payer.get('openid')!=member.openid
        or not isinstance(transaction,str) or not 1<=len(transaction)<=64):
        raise HTTPException(400,'支付金额、身份或交易号不匹配')
    if order.status in {'paid','refunding','refunded'}:
        if order.wechat_transaction_id!=transaction:
            raise HTTPException(409,'支付交易号不一致')
        return order
    if order.status!='pending':
        raise HTTPException(409,'支付通知与本地订单状态冲突，需人工核查')
    order.wechat_transaction_id=transaction
    if order.order_type=='ticket':
        order.cash_paid,order.bonus_paid=order.pay_amount,0
    OrderService.fulfill(db,order)
    db.flush()
    return order


@router.post('/payment/wechat/notify')
async def notify(request: Request, db=Depends(session)):
    chunks=[];size=0
    async for chunk in request.stream():
        size+=len(chunk)
        if size>65536:raise HTTPException(413,'支付通知过大')
        chunks.append(chunk)
    def process():
        data=WechatPay().decode_notification(request.headers,b''.join(chunks))
        try:
            settle_notification(db,data)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409,'支付交易号或订单记录冲突，请人工核查')
    await run_in_threadpool(process)
    return Response(status_code=204)
