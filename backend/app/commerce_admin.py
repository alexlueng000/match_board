"""Read-only commerce audit plus coupon administration; V1 routes stay unchanged."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from .db import Order, Ticket, UserCoupon, User, Refund, now
from .main import session, admin
from .commerce import record, order_json, CouponService
from .tickets import ticket_json, filter_ticket_status

router=APIRouter(prefix='/commerce',tags=['交易管理'])


def page(db,model,query,before,serialize):
    if before:query=query.where(model.id<before)
    rows=db.scalars(query.order_by(model.id.desc()).limit(51)).all()
    items=[]
    for row in rows[:50]:
        item=serialize(db,row)
        user=db.get(User,row.user_id)
        item.update(nickname=user.nickname,member_code=user.member_code)
        items.append(item)
    return dict(items=items,next_cursor=rows[49].id if len(rows)>50 else None)


@router.get('/orders')
def orders(order_type: str = '',status: str = '',user_id: int | None = Query(None,ge=1),before: int | None = Query(None,ge=1),db=Depends(session),a=Depends(admin)):
    if order_type not in {'','ticket','recharge'} or status not in {'','pending','paid','cancelled','expired','refunding','refunded'}:
        raise HTTPException(422,'订单筛选条件无效')
    query=select(Order)
    if order_type:query=query.where(Order.order_type==order_type)
    if status:query=query.where(Order.status==status)
    if user_id:query=query.where(Order.user_id==user_id)
    return page(db,Order,query,before,order_json)


@router.get('/tickets')
def tickets(status: str = '',user_id: int | None = Query(None,ge=1),before: int | None = Query(None,ge=1),db=Depends(session),a=Depends(admin)):
    if status not in {'','unused','redeemed','expired','cancelled'}:raise HTTPException(422,'门票筛选条件无效')
    query=select(Ticket)
    query=filter_ticket_status(query,status)
    if user_id:query=query.where(Ticket.user_id==user_id)
    return page(db,Ticket,query,before,lambda db,t:ticket_json(db,t,staff=True))


@router.get('/coupons')
def coupons(status: str = '',user_id: int | None = Query(None,ge=1),before: int | None = Query(None,ge=1),db=Depends(session),a=Depends(admin)):
    if status not in {'','unused','locked','used','expired','cancelled'}:raise HTTPException(422,'优惠券筛选条件无效')
    query=select(UserCoupon)
    at = now()
    if status:query=query.where(CouponService.status_expression(at)==status)
    if user_id:query=query.where(UserCoupon.user_id==user_id)
    return page(db,UserCoupon,query,before,lambda db,c:CouponService.serialize(c, at))


@router.get('/refunds')
def refunds(db=Depends(session),a=Depends(admin)):
    return {'enabled':False,'policy_status':'pending_confirmation','items':[record(r) for r in db.scalars(select(Refund).order_by(Refund.id.desc()).limit(100)).all()],
        'message':'退款、赠送余额回收和返券规则尚待确认，退款执行暂未开放'}


@router.post('/orders/{number}/refund')
def reserved_refund(number: str, db=Depends(session),a=Depends(admin)):
    if not db.scalar(select(Order).where(Order.order_no==number)):raise HTTPException(404,'订单不存在')
    raise HTTPException(501,'退款执行接口已预留；退款、赠送回收和返券规则待确认后启用')
