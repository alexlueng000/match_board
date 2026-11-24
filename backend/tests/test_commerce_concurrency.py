"""Real MySQL row-lock and duplicate-delivery checks, never SQLite substitutes."""
import os
from concurrent.futures import ThreadPoolExecutor
import pytest
from sqlalchemy import select,func
from test_workflows import client
from test_commerce_orders import shop,issue,create
from test_wechat_pay import keys,send,notification
from app import main
from app.db import Order,Ticket,WalletTransaction,RechargePlan

pytestmark=pytest.mark.skipif(not os.environ.get('TEST_DATABASE_URL'),reason='requires disposable MySQL test database')


def parallel(fn,n=2):
    with ThreadPoolExecutor(max_workers=n) as pool:return list(pool.map(fn,range(n)))


def test_simultaneous_create_and_balance_pay_only_charge_once(shop):
    c,h,uid,pid,gid=shop
    issue(shop,'REGULAR_50_OFF','coupon')
    c.post(f'/users/{uid}/wallet/adjust',json=dict(cash_change=5000,reason='并发测试',request_id='seed'))
    results=parallel(lambda _:create(shop))
    assert all(r.status_code==200 for r in results)
    assert len({r.json()['id'] for r in results})==1
    order=results[0].json()
    statuses=parallel(lambda _:c.post('/mini/orders/'+order['order_no']+'/balance-pay',headers=h).status_code)
    assert statuses==[200,200]
    assert c.get('/mini/wallet',headers=h).json()['total_balance']==2500
    assert len(c.get('/mini/wallet/transactions',headers=h).json()['items'])==2
    with main.Session() as db:assert db.scalar(select(func.count(Ticket.id)))==1


def test_two_orders_cannot_share_coupon_or_overdraw_wallet(shop):
    c,h,uid,pid,gid=shop
    issue(shop,'REGULAR_50_OFF','coupon')
    c.post(f'/users/{uid}/wallet/adjust',json=dict(cash_change=5000,reason='并发测试',request_id='seed'))
    orders=[r.json() for r in parallel(lambda i:create(shop,key='different-'+str(i)))]
    assert sorted(o['pay_amount'] for o in orders)==[2500,3680]
    assert sum(o['coupon_id'] is not None for o in orders)==1
    statuses=parallel(lambda i:c.post('/mini/orders/'+orders[i]['order_no']+'/balance-pay',headers=h).status_code)
    assert sorted(statuses)==[200,409]
    assert c.get('/mini/wallet',headers=h).json()['total_balance'] in {2500,1320}
    with main.Session() as db:assert db.scalar(select(func.count(Ticket.id)))==1


def test_simultaneous_callbacks_credit_once_and_redeem_once(shop,keys):
    c,h,uid,pid,gid=shop
    with main.Session.begin() as db:
        p=RechargePlan(code='parallel-plan',name='500送100',pay_amount=50000,bonus_amount=10000);db.add(p);db.flush();plan=p.id
    recharge=c.post('/mini/orders',headers=h,json=dict(request_id='parallel-recharge',recharge_plan_id=plan,payment_method='wechat')).json()
    data=notification(recharge,'shop-a')
    assert parallel(lambda _:send(c,keys,data).status_code,4)==[204]*4
    assert c.get('/mini/wallet',headers=h).json()['total_balance']==60000
    assert len(c.get('/mini/wallet/transactions',headers=h).json()['items'])==2
    order=create(shop).json();paid=c.post('/mini/orders/'+order['order_no']+'/balance-pay',headers=h).json()
    with main.Session() as db:token=db.scalar(select(Ticket.redeem_token).where(Ticket.id==paid['ticket_id']))
    statuses=parallel(lambda _:c.post('/commerce/tickets/redeem',json={'token':token}).status_code)
    assert sorted(statuses)==[200,409]
    assert c.post('/commerce/tickets/lookup',json={'token':token}).json()['redeemed_by']
