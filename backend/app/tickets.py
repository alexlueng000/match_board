"""Purchased tickets are separate from V1 awards and use high-entropy tokens."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, or_, and_
from .db import Ticket, Order, User, Admin, now
from .main import session, admin
from .mini import player
from .commerce import lock_member

router=APIRouter(tags=['电子门票'])


def ticket_json(db,ticket,owner=False,staff=False):
    order=db.get(Order,ticket.order_id)
    expired=ticket.status=='unused' and ticket.expires_at is not None and ticket.expires_at<=now()
    result=dict(id=ticket.id,ticket_no=ticket.ticket_no,event_type=ticket.event_type,status='expired' if expired else ticket.status,
        product_name=order.product_name,order_no=order.order_no,pay_amount=order.pay_amount,
        purchased_at=order.paid_at,issued_at=ticket.issued_at,expires_at=ticket.expires_at,
        redeemed_at=ticket.redeemed_at,redeemed_by=ticket.redeemed_by)
    if staff:
        user=db.get(User,ticket.user_id)
        operator=db.get(Admin,ticket.redeemed_by) if ticket.redeemed_by else None
        result.update(user_id=user.id,nickname=user.nickname,member_code=user.member_code,avatar_url=user.avatar_url,
            redeemed_by_name=operator.username if operator else None)
    if owner and result['status']=='unused':
        import qrcode
        qr=qrcode.QRCode(box_size=1,border=4)
        qr.add_data('NUTS:PAID:'+ticket.redeem_token);qr.make(fit=True)
        result['qr_matrix']=qr.get_matrix()
    return result


def filter_ticket_status(query,status):
    if status=='unused':
        return query.where(Ticket.status=='unused',or_(Ticket.expires_at.is_(None),Ticket.expires_at>now()))
    if status=='expired':
        return query.where(or_(Ticket.status=='expired',and_(Ticket.status=='unused',Ticket.expires_at<=now())))
    return query.where(Ticket.status==status) if status else query


@router.get('/mini/tickets')
def my_tickets(status: str = '', before: int | None = Query(None,ge=1), db=Depends(session), user=Depends(player)):
    if status not in {'','unused','redeemed','expired','cancelled'}:
        raise HTTPException(422,'门票状态无效')
    query=select(Ticket).where(Ticket.user_id==user.id)
    query=filter_ticket_status(query,status)
    if before:query=query.where(Ticket.id<before)
    rows=db.scalars(query.order_by(Ticket.id.desc()).limit(51)).all()
    return dict(items=[ticket_json(db,t) for t in rows[:50]],next_cursor=rows[49].id if len(rows)>50 else None)


@router.get('/mini/tickets/{tid}')
def my_ticket(tid: int, db=Depends(session), user=Depends(player)):
    ticket=db.scalar(select(Ticket).where(Ticket.id==tid,Ticket.user_id==user.id))
    if not ticket:raise HTTPException(404,'门票不存在')
    return ticket_json(db,ticket,owner=True)


class Token(BaseModel):
    token: str = Field(min_length=43,max_length=43,pattern=r'^[A-Za-z0-9_-]+$')


@router.post('/commerce/tickets/lookup')
def lookup(body: Token, db=Depends(session), a=Depends(admin)):
    ticket=db.scalar(select(Ticket).where(Ticket.redeem_token==body.token))
    if not ticket:raise HTTPException(404,'门票不存在')
    return ticket_json(db,ticket,staff=True)


@router.post('/commerce/tickets/redeem')
def redeem(body: Token, db=Depends(session), a=Depends(admin)):
    original=db.scalar(select(Ticket).where(Ticket.redeem_token==body.token))
    if not original:raise HTTPException(404,'门票不存在')
    # Same member -> order -> ticket lock order will be used by refund operations.
    lock_member(db,original.user_id)
    db.scalar(select(Order).where(Order.id==original.order_id).with_for_update())
    ticket=db.scalar(select(Ticket).where(Ticket.id==original.id).with_for_update().execution_options(populate_existing=True))
    if ticket.status!='unused' or (ticket.expires_at and ticket.expires_at<=now()):
        raise HTTPException(409,'门票已核销或失效，请重新查询核销记录')
    ticket.status,ticket.redeemed_at,ticket.redeemed_by='redeemed',now(),a.id
    db.commit()
    return ticket_json(db,ticket,staff=True)
