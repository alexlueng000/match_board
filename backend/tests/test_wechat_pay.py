import base64
import json
import re
import time
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException
from sqlalchemy import select, func
from test_workflows import client
from test_commerce_orders import shop
from app import main
from app.db import settings, RechargePlan, Ticket, WalletTransaction
from app.wechat_pay import WechatPay


@pytest.fixture()
def keys(tmp_path,monkeypatch):
    merchant=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    platform=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    private=tmp_path/'merchant.pem';public=tmp_path/'wechat.pem'
    private.write_bytes(merchant.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    public.write_bytes(platform.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
    config=dict(wechat_pay_enabled=True,wechat_app_id='wx-test',wechat_mch_id='mch-test',wechat_mch_serial_no='serial-test',wechat_private_key_path=str(private),wechat_api_v3_key='a'*32,wechat_pay_notify_url='https://example.test/api/payment/wechat/notify',wechat_pay_public_key_id='PUB_KEY_ID_TEST',wechat_pay_public_key_path=str(public))
    for k,v in config.items():monkeypatch.setattr(settings,k,v)
    def signed(body,timestamp=None):
        stamp=str(timestamp or int(time.time()));nonce='test-nonce'
        signature=platform.sign(stamp.encode()+b'\n'+nonce.encode()+b'\n'+body+b'\n',padding.PKCS1v15(),hashes.SHA256())
        return {'Wechatpay-Timestamp':stamp,'Wechatpay-Nonce':nonce,'Wechatpay-Serial':'PUB_KEY_ID_TEST','Wechatpay-Signature':base64.b64encode(signature).decode()}
    return merchant,platform,signed


def notification(order,openid,**patch):
    return dict(appid='wx-test',mchid='mch-test',trade_state='SUCCESS',out_trade_no=order['order_no'],transaction_id='WX-'+order['order_no'],amount={'total':order['pay_amount'],'currency':'CNY'},payer={'openid':openid},**patch)


def send(c,keys,data,**patch):
    nonce='123456789012';associated='transaction'
    ciphertext=AESGCM(b'a'*32).encrypt(nonce.encode(),json.dumps(data).encode(),associated.encode())
    event=dict(id='event-test',event_type='TRANSACTION.SUCCESS',resource_type='encrypt-resource',resource=dict(algorithm='AEAD_AES_256_GCM',ciphertext=base64.b64encode(ciphertext).decode(),nonce=nonce,associated_data=associated))
    body=json.dumps(event).encode();headers=keys[2](body);headers.update(patch)
    return c.post('/payment/wechat/notify',content=body,headers={**headers,'Content-Type':'application/json'})


def test_signed_recharge_callback_is_atomic_and_idempotent(shop,keys):
    c,h,uid,pid,gid=shop
    with main.Session.begin() as db:
        plan=RechargePlan(code='500',name='500送100',pay_amount=50000,bonus_amount=10000)
        db.add(plan);db.flush();planid=plan.id
    order=c.post('/mini/orders',headers=h,json=dict(request_id='recharge-1',recharge_plan_id=planid,payment_method='wechat')).json()
    assert order['status']=='pending' and order['bonus_amount']==10000
    data=notification(order,'shop-a')
    assert send(c,keys,data).status_code==204
    assert send(c,keys,data).status_code==204
    wallet=c.get('/mini/wallet',headers=h).json()
    assert (wallet['cash_balance'],wallet['bonus_balance'])==(50000,10000)
    logs=c.get('/mini/wallet/transactions',headers=h).json()['items']
    assert len(logs)==2 and {l['type'] for l in logs}=={'recharge','recharge_bonus'}
    with main.Session() as db:
        assert db.scalar(select(func.count(Ticket.id)))==0


def test_invalid_callback_cannot_issue_ticket_or_debit(shop,keys):
    c,h,uid,pid,gid=shop
    order=c.post('/mini/orders',headers=h,json=dict(request_id='wx-ticket',product_id=pid,payment_method='wechat')).json()
    data=notification(order,'shop-a')
    for patch in [dict(amount={'total':1,'currency':'CNY'}),dict(mchid='wrong'),dict(appid='wrong'),dict(payer={'openid':'other'}),dict(trade_state='NOTPAY')]:
        invalid={**data,**patch}
        assert send(c,keys,invalid).status_code==400
    assert send(c,keys,data,**{'Wechatpay-Signature':'WECHATPAY/SIGNTEST/invalid'}).status_code==400
    assert c.get('/mini/orders/'+order['order_no'],headers=h).json()['status']=='pending'
    assert send(c,keys,data).status_code==204
    paid=c.get('/mini/orders/'+order['order_no'],headers=h).json()
    assert paid['ticket_id'] and paid['status']=='paid'
    assert send(c,keys,data).status_code==204
    assert send(c,keys,{**data,'transaction_id':'DIFFERENT'}).status_code==409
    with main.Session() as db:
        assert db.scalar(select(func.count(Ticket.id)))==1
        assert db.scalar(select(func.count(WalletTransaction.id)))==0


def test_provider_signs_requests_verifies_responses_and_builds_mini_parameters(shop,keys,monkeypatch):
    import httpx
    c,h,uid,pid,gid=shop
    order=c.post('/mini/orders',headers=h,json=dict(request_id='prepay',product_id=pid,payment_method='wechat')).json()
    calls=[]
    def remote(method,url,content,headers,timeout):
        auth=dict(re.findall(r'(\w+)="([^"]*)"',headers['Authorization']))
        path=url.removeprefix('https://api.mch.weixin.qq.com')
        message=f"{method}\n{path}\n{auth['timestamp']}\n{auth['nonce_str']}\n".encode()+content+b'\n'
        keys[0].public_key().verify(base64.b64decode(auth['signature']),message,padding.PKCS1v15(),hashes.SHA256())
        calls.append(json.loads(content))
        body=b'{"prepay_id":"valid-prepay-id"}'
        return httpx.Response(200,content=body,headers=keys[2](body))
    monkeypatch.setattr(httpx,'request',remote)
    result=c.post('/mini/orders/'+order['order_no']+'/wechat-prepay',headers=h)
    assert result.status_code==200,result.text
    params=result.json();message=f"wx-test\n{params['timeStamp']}\n{params['nonceStr']}\n{params['package']}\n".encode()
    keys[0].public_key().verify(base64.b64decode(params['paySign']),message,padding.PKCS1v15(),hashes.SHA256())
    assert 6<=len(calls[0]['out_trade_no'])<=32
    assert calls[0]['amount']['total']==3680 and calls[0]['payer']['openid']=='shop-a'
    assert c.post('/mini/orders/'+order['order_no']+'/wechat-prepay',headers=h).status_code==200
    assert len(calls)==1
    assert c.get('/mini/orders/'+order['order_no'],headers=h).json()['status']=='pending'
    monkeypatch.setattr(httpx,'request',lambda *a,**kw:httpx.Response(200,content=b'{"prepay_id":"forged"}',headers={}))
    with pytest.raises(HTTPException):WechatPay().call('POST','/v3/pay/transactions/jsapi',{})
    with pytest.raises(HTTPException):WechatPay().verify(keys[2](b'{}',int(time.time())-301),b'{}')


def test_wechat_cancel_requires_verified_remote_close_before_unlock(shop,keys,monkeypatch):
    c,h,uid,pid,gid=shop
    issued=c.post('/commerce/coupons',json=dict(user_id=uid,coupon_type='REGULAR_50_OFF',request_id='c1',reason='测试')).json()
    order=c.post('/mini/orders',headers=h,json=dict(request_id='cancel',product_id=pid,payment_method='wechat')).json()
    remote=dict(appid='wx-test',mchid='mch-test',out_trade_no=order['order_no'],trade_state='SUCCESS')
    monkeypatch.setattr(WechatPay,'query',lambda self,n:remote)
    assert c.post('/mini/orders/'+order['order_no']+'/cancel',headers=h).status_code==409
    assert c.get('/mini/coupons',headers=h).json()[0]['status']=='locked'
    remote['trade_state']='NOTPAY'
    def fail(*a):raise HTTPException(502,'network failure')
    monkeypatch.setattr(WechatPay,'close',fail)
    assert c.post('/mini/orders/'+order['order_no']+'/cancel',headers=h).status_code==502
    assert c.get('/mini/coupons',headers=h).json()[0]['status']=='locked'
    monkeypatch.setattr(WechatPay,'close',lambda *a:{})
    assert c.post('/mini/orders/'+order['order_no']+'/cancel',headers=h).json()['status']=='cancelled'
    assert c.get('/mini/coupons',headers=h).json()[0]['status']=='unused'


def test_recharge_callback_rolls_back_both_balances_on_failure_and_survives_disabled_switch(shop,keys,monkeypatch):
    from app.wallets import WalletService
    c,h,uid,pid,gid=shop
    with main.Session.begin() as db:
        plan=RechargePlan(code='rollback',name='500送100',pay_amount=50000,bonus_amount=10000)
        db.add(plan);db.flush();planid=plan.id
    order=c.post('/mini/orders',headers=h,json=dict(request_id='rollback-recharge',recharge_plan_id=planid,payment_method='wechat')).json()
    data=notification(order,'shop-a')
    original=WalletService.change
    def fail(db,user_id,**kwargs):
        result=original(db,user_id,**kwargs)
        if kwargs['kind']=='recharge_bonus':raise HTTPException(503,'模拟赠送流水写入失败')
        return result
    monkeypatch.setattr(WalletService,'change',fail)
    assert send(c,keys,data).status_code==503
    assert c.get('/mini/wallet',headers=h).json()['total_balance']==0
    assert c.get('/mini/wallet/transactions',headers=h).json()['items']==[]
    assert c.get('/mini/orders/'+order['order_no'],headers=h).json()['status']=='pending'
    monkeypatch.setattr(WalletService,'change',original)
    monkeypatch.setattr(settings,'wechat_pay_enabled',False)
    assert c.get('/mini/payment-options',headers=h).json()['wechat_enabled'] is False
    # Disabling NEW payment attempts must not discard legitimate outstanding callbacks.
    assert send(c,keys,data).status_code==204
    assert c.get('/mini/wallet',headers=h).json()['total_balance']==60000


def test_cancel_before_prepay_requires_verified_missing_order(shop, keys, monkeypatch):
    import httpx
    from test_commerce_orders import issue, create
    c, headers, _, _, _ = shop
    coupon = issue(shop, 'REGULAR_50_OFF', 'coupon')
    order = c.post('/mini/orders', headers=headers, json=dict(
        request_id='before-prepay', product_id=shop[3], payment_method='wechat')).json()
    path = '/mini/orders/' + order['order_no'] + '/cancel'
    body = b'{"code":"ORDER_NOT_EXIST"}'
    for status, content, signed, expected in [
        (404, body, False, 400),
        (503, body, True, 502),
        (200, b'null', True, 502),
        (404, b'{"code":"OTHER"}', True, 502),
        (404, body, True, 200),
    ]:
        def remote(method, url, **kwargs):
            assert method == 'GET' and order['order_no'] in url
            return httpx.Response(status, content=content, headers=keys[2](content) if signed else {})
        monkeypatch.setattr(httpx, 'request', remote)
        assert c.post(path, headers=headers).status_code == expected
        state = c.get('/mini/coupons', headers=headers).json()[0]['status']
        assert state == ('unused' if expected == 200 else 'locked')
    assert create(shop, 'another').json()['coupon_id'] == coupon['id']
