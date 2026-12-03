from test_workflows import client
from datetime import timedelta
import pytest
from fastapi import HTTPException
from sqlalchemy import select, func
from app import main
from app.db import TicketProduct, Ticket, Order, UserCoupon, now
from app.commerce import OrderService


@pytest.fixture()
def shop(client, monkeypatch):
    from app import mini
    monkeypatch.setattr(mini,'exchange_code',lambda code:'shop-'+code)
    login=client.post('/mini/auth',json={'code':'a','nickname':'购票会员'}).json()
    headers={'Authorization':'Bearer '+login['access_token']}
    uid=client.get('/mini/me',headers=headers).json()['id']
    with main.Session.begin() as db:
        regular=TicketProduct(code='REGULAR',name='常规赛',event_type='regular',price=3680)
        gto=TicketProduct(code='GTO',name='GTO',event_type='gto',price=7800)
        db.add_all([regular,gto]);db.flush();pid,gid=regular.id,gto.id
    return client,headers,uid,pid,gid


def issue(shop,kind,key):
    c,h,uid,pid,gid=shop
    r=c.post('/commerce/coupons',json=dict(user_id=uid,coupon_type=kind,reason='名次奖励',request_id=key))
    assert r.status_code==200,r.text
    return r.json()


def create(shop,key='o1',**extra):
    c,h,uid,pid,gid=shop
    return c.post('/mini/orders',headers=h,json=dict(request_id=key,product_id=pid,payment_method='balance',**extra))


def test_coupon_quote_lock_cancel_and_best_fixed_price(shop):
    c,h,uid,pid,gid=shop
    first=issue(shop,'REGULAR_50_OFF','c1');issue(shop,'REGULAR_60_OFF','c2');issue(shop,'GTO_50_OFF','c3')
    assert issue(shop,'REGULAR_50_OFF','c1')['id']==first['id']
    q=c.get(f'/mini/products/{pid}/quote',headers=h).json()
    assert q['pay_amount']==2500 and len(q['coupons'])==2
    order=create(shop).json();assert order['coupon_id']==first['id'] and order['coupon_name']=='常规赛五折券'
    assert create(shop).json()['id']==order['id']
    assert c.get(f'/mini/products/{pid}/quote',headers=h).json()['pay_amount']==3000
    assert c.post(f"/commerce/coupons/{first['id']}/cancel",json={'reason':'撤销'}).status_code==409
    assert c.post('/mini/orders/'+order['order_no']+'/cancel',headers=h).json()['status']=='cancelled'
    assert c.get(f'/mini/products/{pid}/quote',headers=h).json()['pay_amount']==2500
    assert c.post('/mini/orders/'+order['order_no']+'/balance-pay',headers=h).status_code==409
    assert c.post(f"/commerce/coupons/{first['id']}/cancel",json={'reason':'撤销'}).status_code==200
    assert c.get(f'/mini/products/{gid}/quote',headers=h).json()['pay_amount']==3900


def test_reward_coupon_shared_lifecycle(shop):
    from app.db import Reward
    c,h,uid,pid,gid=shop
    with main.Session.begin() as db:
        reward=Reward(user_id=uid,reward_type='REGULAR_50_OFF',reward_name='五折门票',redeem_code='BRIDGE0001',status='pending')
        db.add(reward);db.flush();rid=reward.id
    first=c.get('/mini/coupons',headers=h).json()
    assert len(first)==1 and first[0]['legacy_reward_id']==rid
    assert c.get('/mini/coupons',headers=h).json()[0]['id']==first[0]['id']
    order=create(shop,'bridge').json()
    assert order['pay_amount']==2500
    assert c.post(f'/rewards/{rid}/redeem').status_code==409
    assert c.post('/rewards/redeem-batch',json={'user_id':uid,'reward_ids':[rid]}).status_code==409
    assert c.post(f'/rewards/{rid}/cancel',json={'reason':'撤销'}).status_code==409
    assert c.post('/mini/orders/'+order['order_no']+'/cancel',headers=h).status_code==200
    assert c.post(f'/rewards/{rid}/redeem').status_code==200
    assert c.get('/mini/coupons',headers=h).json()[0]['status']=='used'
    assert c.get(f'/mini/products/{pid}/quote',headers=h).json()['pay_amount']==3680


def test_reward_consumed_by_online_payment(shop):
    from app.db import Reward
    c,h,uid,pid,gid=shop
    with main.Session.begin() as db:
        reward=Reward(user_id=uid,reward_type='REGULAR_50_OFF',reward_name='五折门票',redeem_code='BRIDGE0002',status='pending')
        db.add(reward);db.flush();rid=reward.id
    c.post(f'/users/{uid}/wallet/adjust',json=dict(cash_change=3000,bonus_change=0,reason='测试',request_id='bridge-seed'))
    order=create(shop,'bridge-pay').json()
    assert c.post('/mini/orders/'+order['order_no']+'/balance-pay',headers=h).status_code==200
    with main.Session() as db:
        assert db.get(Reward,rid).status=='redeemed'
    assert c.post(f'/rewards/{rid}/redeem').status_code==409


def test_balance_payment_is_atomic_and_idempotent(shop,monkeypatch):
    c,h,uid,pid,gid=shop
    coupon=issue(shop,'REGULAR_50_OFF','c1')
    order=create(shop).json();path='/mini/orders/'+order['order_no']+'/balance-pay'
    assert c.post(path,headers=h).status_code==409
    assert c.get('/mini/orders/'+order['order_no'],headers=h).json()['status']=='pending'
    assert c.get('/mini/coupons',headers=h).json()[0]['status']=='locked'
    c.post(f'/users/{uid}/wallet/adjust',json=dict(cash_change=2000,bonus_change=1000,reason='线下补录',request_id='seed'))
    original=OrderService.fulfill
    def fail(db,order):
        original(db,order)
        raise HTTPException(503,'模拟出票失败')
    monkeypatch.setattr(OrderService,'fulfill',fail)
    assert c.post(path,headers=h).status_code==503
    assert c.get('/mini/wallet',headers=h).json()['total_balance']==3000
    assert c.get('/mini/coupons',headers=h).json()[0]['status']=='locked'
    monkeypatch.setattr(OrderService,'fulfill',original)
    paid=c.post(path,headers=h).json();assert paid['status']=='paid' and paid['ticket_id']
    assert (paid['cash_paid'],paid['bonus_paid'])==(1500,1000)
    assert c.post(path,headers=h).json()['ticket_id']==paid['ticket_id']
    assert c.get('/mini/wallet',headers=h).json()['total_balance']==500
    assert c.get('/mini/coupons',headers=h).json()[0]['status']=='used'
    with main.Session() as db:
        assert db.scalar(select(func.count(Ticket.id)))==1
    assert c.post('/mini/orders/'+order['order_no']+'/cancel',headers=h).status_code==409


def test_expiration_releases_coupon_and_rejects_late_payment(shop):
    from app.commerce_jobs import expire_orders
    c,h,uid,pid,gid=shop
    issue(shop,'REGULAR_50_OFF','c1');order=create(shop).json()
    with main.Session.begin() as db:
        o=db.scalar(select(Order).where(Order.order_no==order['order_no']))
        o.expires_at=now()-timedelta(seconds=1)
    assert c.post('/mini/orders/'+order['order_no']+'/balance-pay',headers=h).status_code==409
    assert expire_orders()==1 and expire_orders()==0
    assert c.get('/mini/coupons',headers=h).json()[0]['status']=='unused'
    assert c.get('/mini/orders/'+order['order_no'],headers=h).json()['status']=='expired'


def test_order_ownership_server_pricing_and_no_fake_wechat_payment(shop,monkeypatch):
    c,h,uid,pid,gid=shop
    assert c.post('/mini/orders',headers=h,json=dict(request_id='evil',product_id=pid,payment_method='balance',pay_amount=1)).status_code==422
    assert c.post('/mini/orders',headers=h,json=dict(request_id='wx',product_id=pid,payment_method='wechat')).status_code==503
    order=create(shop).json()
    assert c.post('/mini/orders',headers=h,json=dict(request_id='o1',product_id=gid,payment_method='balance')).status_code==409
    login=c.post('/mini/auth',json={'code':'b','nickname':'另一会员'}).json();other={'Authorization':'Bearer '+login['access_token']}
    assert c.get('/mini/orders/'+order['order_no'],headers=other).status_code==404
    assert c.post('/mini/orders/'+order['order_no']+'/balance-pay',headers=other).status_code==404
    assert c.post('/commerce/coupons',headers=h,json=dict(user_id=uid,coupon_type='REGULAR_50_OFF',reason='越权',request_id='evil')).status_code==401


def test_expiry_scan_progresses_past_blocked_page(shop, monkeypatch):
    from app.commerce_jobs import expire_orders
    c, headers, _, _, _ = shop
    first, second = [create(shop, key).json() for key in ('first', 'second')]
    with main.Session.begin() as db:
        for order in db.scalars(select(Order)):
            order.expires_at = now() - timedelta(seconds=1)
    original = OrderService.cancel
    def uncertain(db, uid, number, expired=False):
        if number == first['order_no']:
            raise HTTPException(502, '渠道状态待确认')
        return original(db, uid, number, expired)
    monkeypatch.setattr(OrderService, 'cancel', uncertain)
    assert expire_orders(limit=1) == 1
    states = [c.get('/mini/orders/'+o['order_no'], headers=headers).json()['status'] for o in (first, second)]
    assert states == ['pending', 'expired']
    monkeypatch.setattr(OrderService, 'cancel', original)
    assert expire_orders(limit=1) == 1


def test_expired_coupon_agrees_across_member_admin_and_checkout(shop):
    c, headers, _, pid, _ = shop
    coupon = issue(shop, 'REGULAR_50_OFF', 'expired')
    valid = issue(shop, 'REGULAR_60_OFF', 'valid')
    with main.Session.begin() as db:
        db.get(UserCoupon, coupon['id']).expired_at = now() - timedelta(seconds=1)
    rows = c.get('/mini/coupons', headers=headers).json()
    assert {r['id']:r['status'] for r in rows} == {coupon['id']:'expired', valid['id']:'unused'}
    for status, expected in [('expired', coupon), ('unused', valid)]:
        items = c.get('/commerce/coupons', params={'status':status}).json()['items']
        assert [(r['id'], r['status']) for r in items] == [(expected['id'], status)]
    assert c.get(f'/mini/products/{pid}/quote', headers=headers).json()['coupon_id'] == valid['id']
    assert c.post(f"/commerce/coupons/{coupon['id']}/cancel", json={'reason':'撤销'}).status_code == 409
