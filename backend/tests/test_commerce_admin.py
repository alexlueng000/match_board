from test_workflows import client
from test_commerce_orders import shop,create,issue


def test_admin_audit_filter_coupon_cancel_and_reserved_refund(shop):
    c,h,uid,pid,gid=shop
    coupon=issue(shop,'REGULAR_60_OFF','admin-coupon')
    duplicate=c.post('/commerce/coupons',json=dict(user_id=uid,coupon_type='REGULAR_50_OFF',reason='名次奖励',request_id='admin-coupon'))
    assert duplicate.status_code==409
    assert c.get(f'/commerce/coupons?user_id={uid}&status=unused').json()['items'][0]['id']==coupon['id']
    assert c.post(f"/commerce/coupons/{coupon['id']}/cancel",json={'reason':'误发撤回'}).json()['status']=='cancelled'
    order=create(shop).json()
    assert c.get('/commerce/orders?order_type=ticket&status=pending').json()['items'][0]['order_no']==order['order_no']
    assert c.get('/commerce/orders?order_type=recharge').json()['items']==[]
    assert c.get('/commerce/orders?status=made-up').status_code==422
    assert c.get('/commerce/coupons?status=locked',headers=h).status_code==401
    assert c.get('/commerce/refunds').json()['enabled'] is False
    assert c.post('/commerce/orders/'+order['order_no']+'/refund',json={}).status_code==501
    c.post(f'/users/{uid}/wallet/adjust',json=dict(cash_change=10000,reason='测试',request_id='seed'))
    c.post('/mini/orders/'+order['order_no']+'/balance-pay',headers=h)
    ticket=c.get('/commerce/tickets').json()['items'][0]
    assert ticket['member_code'] and ticket['status']=='unused' and 'redeem_token' not in ticket
