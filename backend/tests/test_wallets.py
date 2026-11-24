from test_workflows import client
import pytest
from fastapi import HTTPException
from sqlalchemy import select, func
from app import main
from app.db import Wallet, Order, TicketProduct, RechargePlan
from app.wallets import WalletService


def member(client):
    return client.post('/users', json={'nickname':'钱包会员'}).json()['id']


def test_wallet_adjustment_is_auditable_idempotent_and_validated(client):
    uid = member(client)
    assert client.get(f'/users/{uid}/wallet').json()['total_balance'] == 0
    with main.Session() as db:
        assert db.scalar(select(func.count(Wallet.id))) == 0
    body = dict(cash_change=50000,bonus_change=10000,reason='线下补录',request_id='test-adjust-1')
    first = client.post(f'/users/{uid}/wallet/adjust', json=body)
    assert first.status_code == 200
    assert first.json()['total_balance'] == 60000
    assert client.post(f'/users/{uid}/wallet/adjust', json=body).json() == first.json()
    assert client.post(f'/users/{uid}/wallet/adjust', json={**body,'cash_change':1}).status_code == 409
    rows = client.get(f'/users/{uid}/wallet/transactions').json()['items']
    assert len(rows) == 1 and rows[0]['operated_by'] is not None
    assert rows[0]['cash_change'] == 50000 and rows[0]['bonus_balance_after'] == 10000
    for patch in [dict(reason=' '),dict(cash_change=0,bonus_change=0),dict(cash_change=1.5),dict(cash_change=True),dict(request_id='')]:
        assert client.post(f'/users/{uid}/wallet/adjust', json={**body,**patch}).status_code == 422
    assert client.post(f'/users/{uid}/wallet/adjust', json={**body,'request_id':'overdraw','cash_change':-50001,'bonus_change':0}).status_code == 409
    assert client.get(f'/users/{uid}/wallet').json()['total_balance'] == 60000
    assert client.get('/users/999999/wallet').status_code == 404


def test_wallet_spend_bonus_first_and_atomic_rollback(client):
    uid=member(client)
    client.post(f'/users/{uid}/wallet/adjust',json=dict(cash_change=50000,bonus_change=10000,reason='补录',request_id='seed'))
    with main.Session.begin() as db:
        product=TicketProduct(code='REGULAR_TEST',name='常规赛',event_type='regular',price=3680)
        db.add(product);db.flush()
        order=Order(user_id=uid,request_id='order-1',order_type='ticket',product_id=product.id,product_name=product.name,original_amount=3680,pay_amount=3680,payment_method='balance')
        db.add(order);db.flush();oid=order.id
        log=WalletService.spend(db,uid,3680,order_id=oid,key='spend-1')
        assert (log.cash_change,log.bonus_change)==(0,-3680)
        assert WalletService.spend(db,uid,3680,order_id=oid,key='spend-1').id==log.id
    with pytest.raises(RuntimeError), main.Session.begin() as db:
        WalletService.spend(db,uid,10000,order_id=oid,key='rolled-back')
        raise RuntimeError('simulate failure after debit')
    assert client.get(f'/users/{uid}/wallet').json()['bonus_balance']==6320
    with main.Session.begin() as db:
        log=WalletService.spend(db,uid,10000,order_id=oid,key='spend-2')
        assert (log.cash_change,log.bonus_change)==(-3680,-6320)
    with pytest.raises(HTTPException), main.Session.begin() as db:
        WalletService.spend(db,uid,999999,order_id=oid,key='overdraw')
    assert client.get(f'/users/{uid}/wallet').json()['total_balance']==46320
    assert len(client.get(f'/users/{uid}/wallet/transactions').json()['items'])==3


def test_member_permissions_pagination_and_recharge_config(client,monkeypatch):
    from app import mini
    monkeypatch.setattr(mini,'exchange_code',lambda code:'wallet-'+code)
    login=client.post('/mini/auth',json={'code':'alice','nickname':'Alice'}).json()
    headers={'Authorization':'Bearer '+login['access_token']}
    uid=client.get('/mini/me',headers=headers).json()['id']
    for i in range(3):
        assert client.post(f'/users/{uid}/wallet/adjust',json=dict(cash_change=100,reason='补录',request_id=f'adjust-{i}')).status_code==200
    assert client.get('/mini/wallet',headers=headers).json()['cash_balance']==300
    assert client.get(f'/users/{uid}/wallet',headers=headers).status_code==401
    assert client.post(f'/users/{uid}/wallet/adjust',headers=headers,json=dict(cash_change=100,reason='不应成功',request_id='evil')).status_code==401
    page=client.get('/mini/wallet/transactions?limit=2',headers=headers).json()
    next_page=client.get('/mini/wallet/transactions?limit=2&before='+str(page['next_cursor']),headers=headers).json()
    assert len(page['items'])==2 and len(next_page['items'])==1
    assert next_page['next_cursor'] is None
    assert not {r['id'] for r in page['items']} & {r['id'] for r in next_page['items']}
    assert client.get('/mini/wallet/transactions?limit=1000',headers=headers).status_code==422
    with main.Session.begin() as db:
        db.add(RechargePlan(code='P1',name='500送100',pay_amount=50000,bonus_amount=10000))
        db.add(RechargePlan(code='P2',name='停用',pay_amount=100000,bonus_amount=30000,status='inactive'))
    plans=client.get('/mini/recharge-plans',headers=headers).json()
    assert len(plans)==1 and plans[0]['pay_amount']==50000
