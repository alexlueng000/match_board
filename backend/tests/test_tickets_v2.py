from test_workflows import client
from test_commerce_orders import shop,create
from sqlalchemy import select
from app import main
from app.db import Ticket


def test_ticket_ownership_random_qr_staff_preview_and_single_redemption(shop):
    c,h,uid,pid,gid=shop
    c.post(f'/users/{uid}/wallet/adjust',json=dict(cash_change=10000,reason='测试',request_id='seed'))
    order=create(shop).json()
    paid=c.post('/mini/orders/'+order['order_no']+'/balance-pay',headers=h).json()
    tid=paid['ticket_id']
    detail=c.get('/mini/tickets/'+str(tid),headers=h).json()
    assert detail['qr_matrix'] and detail['status']=='unused' and detail['ticket_no'].startswith('T')
    assert 'redeem_token' not in detail
    other=c.post('/mini/auth',json={'code':'b','nickname':'另一位'}).json()
    assert c.get('/mini/tickets/'+str(tid),headers={'Authorization':'Bearer '+other['access_token']}).status_code==404
    with main.Session() as db:token=db.scalar(select(Ticket.redeem_token).where(Ticket.id==tid))
    assert len(token)==43
    assert c.post('/commerce/tickets/lookup',headers=h,json={'token':token}).status_code==401
    preview=c.post('/commerce/tickets/lookup',json={'token':token}).json()
    assert preview['status']=='unused' and preview['member_code'] and preview['nickname']
    assert c.get('/mini/tickets/'+str(tid),headers=h).json()['status']=='unused'
    redeemed=c.post('/commerce/tickets/redeem',json={'token':token}).json()
    assert redeemed['status']=='redeemed' and redeemed['redeemed_by'] and redeemed['redeemed_at'] and redeemed['redeemed_by_name']
    assert c.post('/commerce/tickets/redeem',json={'token':token}).status_code==409
    detail=c.get('/mini/tickets/'+str(tid),headers=h).json()
    assert detail['status']=='redeemed' and 'qr_matrix' not in detail
    assert len(c.get('/mini/tickets?status=redeemed',headers=h).json()['items'])==1
    assert c.post('/commerce/tickets/lookup',json={'token':'x'*43}).status_code==404
    assert c.post('/commerce/tickets/lookup',json={'token':'1'}).status_code==422


def test_expired_ticket_is_never_shown_as_usable_or_redeemable(shop):
    from datetime import timedelta
    from app.db import now
    c,h,uid,pid,gid=shop
    c.post(f'/users/{uid}/wallet/adjust',json=dict(cash_change=10000,reason='测试',request_id='seed'))
    order=create(shop).json();paid=c.post('/mini/orders/'+order['order_no']+'/balance-pay',headers=h).json()
    with main.Session.begin() as db:
        ticket=db.get(Ticket,paid['ticket_id']);ticket.expires_at=now()-timedelta(seconds=1);token=ticket.redeem_token
    assert c.get('/mini/tickets?status=unused',headers=h).json()['items']==[]
    assert c.get('/mini/tickets?status=expired',headers=h).json()['items'][0]['status']=='expired'
    assert c.get('/commerce/tickets?status=unused').json()['items']==[]
    assert c.post('/commerce/tickets/redeem',json={'token':token}).status_code==409
    assert 'qr_matrix' not in c.get('/mini/tickets/'+str(paid['ticket_id']),headers=h).json()
