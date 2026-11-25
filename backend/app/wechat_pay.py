"""WeChat Pay API v3, ordinary merchant, pinned WeChat Pay public key mode.

References: official merchant docs 4012791897, 4013053249, 4012791861.
Private key signs requests; WeChat's public key verifies responses AND callbacks.
"""
import base64
import json
import re
import secrets
import time
from pathlib import Path
from urllib.parse import quote, urlparse
import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidSignature, InvalidTag
from fastapi import HTTPException
from .db import settings


class WechatPay:
    def __init__(self, config=None):
        self.config = config or settings

    def public_key(self):
        try:
            key=serialization.load_pem_public_key(Path(self.config.wechat_pay_public_key_path).read_bytes())
            if not isinstance(key,rsa.RSAPublicKey) or key.key_size < 2048:
                raise ValueError()
            return key
        except (OSError,ValueError,TypeError):
            raise HTTPException(503,'微信支付验签公钥未正确配置')

    def private_key(self):
        try:
            key=serialization.load_pem_private_key(Path(self.config.wechat_private_key_path).read_bytes(),password=None)
            if not isinstance(key,rsa.RSAPrivateKey) or key.key_size < 2048:
                raise ValueError()
            return key
        except (OSError,ValueError,TypeError):
            raise HTTPException(503,'微信支付商户私钥未正确配置')

    def require_enabled(self):
        if not self.config.wechat_pay_enabled:
            raise HTTPException(503,'微信支付暂未开放')
        self.require_configured()

    def require_configured(self):
        c=self.config
        if not all([c.wechat_app_id,c.wechat_mch_id,c.wechat_mch_serial_no,c.wechat_pay_public_key_id]) or len(c.wechat_api_v3_key.encode()) != 32 or urlparse(c.wechat_pay_notify_url).scheme != 'https' or not urlparse(c.wechat_pay_notify_url).netloc:
            raise HTTPException(503,'微信支付配置尚未完成')
        self.private_key();self.public_key()

    def available(self):
        try:
            self.require_enabled()
            return True
        except HTTPException:
            return False

    def sign(self, message):
        return base64.b64encode(self.private_key().sign(message,padding.PKCS1v15(),hashes.SHA256())).decode()

    def verify(self, headers, body):
        h={k.lower():v for k,v in headers.items()}
        try:
            stamp,nonce,signature,serial=(h['wechatpay-timestamp'],h['wechatpay-nonce'],h['wechatpay-signature'],h['wechatpay-serial'])
            if not self.config.wechat_pay_public_key_id or serial != self.config.wechat_pay_public_key_id or abs(time.time()-int(stamp))>300:
                raise ValueError()
            message=stamp.encode()+b'\n'+nonce.encode()+b'\n'+body+b'\n'
            self.public_key().verify(base64.b64decode(signature,validate=True),message,padding.PKCS1v15(),hashes.SHA256())
        except (KeyError,ValueError,InvalidSignature,TypeError):
            raise HTTPException(400,'微信支付签名校验失败')

    def call(self, method, path, payload=None, *, allow_missing_order=False):
        self.require_configured()
        body=json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode() if payload is not None else b''
        timestamp,nonce=str(int(time.time())),secrets.token_hex(16)
        signature=self.sign(method.encode()+b'\n'+path.encode()+b'\n'+timestamp.encode()+b'\n'+nonce.encode()+b'\n'+body+b'\n')
        auth=f'WECHATPAY2-SHA256-RSA2048 mchid="{self.config.wechat_mch_id}",nonce_str="{nonce}",timestamp="{timestamp}",serial_no="{self.config.wechat_mch_serial_no}",signature="{signature}"'
        try:
            response=httpx.request(method,'https://api.mch.weixin.qq.com'+path,content=body,
                headers={'Authorization':auth,'Content-Type':'application/json','Accept':'application/json'},timeout=10)
        except httpx.HTTPError:
            raise HTTPException(502,'微信支付网络异常，请查询原订单后重试')
        self.verify(response.headers,response.content)
        if allow_missing_order and response.status_code == 404:
            try:
                error = response.json()
            except ValueError:
                error = None
            if isinstance(error, dict) and error.get('code') == 'ORDER_NOT_EXIST':
                return None
        if response.status_code>=400:
            # Do not expose provider bodies, merchant identifiers or signed requests.
            raise HTTPException(502,'微信支付处理未完成，请查询原订单后重试')
        try:
            result = response.json() if response.content else {}
            if not isinstance(result, dict):
                raise ValueError('Expected a JSON object')
            return result
        except ValueError:
            raise HTTPException(502,'微信支付响应格式异常')

    def prepay(self, order, openid):
        if not re.fullmatch(r'[A-Za-z0-9_\-|*]{6,32}',order.order_no):
            raise HTTPException(409,'订单号不符合微信支付规则，请关闭后重新下单')
        payload=dict(appid=self.config.wechat_app_id,mchid=self.config.wechat_mch_id,
            description=order.product_name,out_trade_no=order.order_no,
            notify_url=self.config.wechat_pay_notify_url,
            amount={'total':order.pay_amount,'currency':'CNY'},payer={'openid':openid},
            time_expire=order.expires_at.isoformat(timespec='seconds')+'+08:00')
        result=self.call('POST','/v3/pay/transactions/jsapi',payload)
        prepay_id=result.get('prepay_id')
        if not isinstance(prepay_id,str) or not 1<=len(prepay_id)<=128:
            raise HTTPException(502,'微信支付未返回有效预支付标识')
        return prepay_id

    def parameters(self, prepay_id):
        timestamp,nonce=str(int(time.time())),secrets.token_hex(16)
        package='prepay_id='+prepay_id
        sign=self.sign(f'{self.config.wechat_app_id}\n{timestamp}\n{nonce}\n{package}\n'.encode())
        return dict(timeStamp=timestamp,nonceStr=nonce,package=package,signType='RSA',paySign=sign)

    def query(self, number):
        return self.call('GET','/v3/pay/transactions/out-trade-no/'+quote(number,safe='')+'?mchid='+quote(self.config.wechat_mch_id,safe=''), allow_missing_order=True)

    def close(self, number):
        return self.call('POST','/v3/pay/transactions/out-trade-no/'+quote(number,safe='')+'/close',{'mchid':self.config.wechat_mch_id})

    def decode_notification(self, headers, body):
        self.verify(headers,body)
        try:
            notification=json.loads(body)
            if notification['event_type']!='TRANSACTION.SUCCESS' or notification['resource_type']!='encrypt-resource':
                raise ValueError()
            resource=notification['resource']
            if resource['algorithm']!='AEAD_AES_256_GCM':
                raise ValueError()
            decrypted=AESGCM(self.config.wechat_api_v3_key.encode()).decrypt(resource['nonce'].encode(),
                base64.b64decode(resource['ciphertext'],validate=True),resource.get('associated_data','').encode())
            data=json.loads(decrypted)
            if not isinstance(data,dict):raise ValueError()
            return data
        except (KeyError,ValueError,InvalidTag,TypeError,AttributeError):
            raise HTTPException(400,'微信支付通知格式或解密校验失败')
