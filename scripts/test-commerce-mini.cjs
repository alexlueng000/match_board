const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const vm=require('node:vm');const ts=require('../frontend/node_modules/typescript');
function setup(path='commerce'){
 let page,handler=async()=>({}),paymentFailure=null;const storage=new Map(),calls=[];let serial=0;
 const wx={getStorageSync:k=>storage.get(k),setStorageSync:(k,v)=>storage.set(k,v),removeStorageSync:k=>storage.delete(k),getSystemInfoSync:()=>({windowWidth:375}),navigateTo:()=>{},showModal:o=>o.success({confirm:true}),requestPayment:o=>paymentFailure?o.fail({errMsg:paymentFailure}):o.success({}),getRandomValues:o=>o.success({randomValues:new Uint8Array(16).fill(++serial).buffer}),createCanvasContext:()=>({setFillStyle(){},fillRect(){},draw(){}})};
 class RequestError extends Error{constructor(message,statusCode){super(message);this.statusCode=statusCode}}
 const api={request:async(p,m='GET',b)=>{calls.push({p,m,b});return handler(p,m,b)},staffRequest:async(p,m='GET',b)=>{calls.push({p,m,b});return handler(p,m,b)},loggedIn:()=>true,goLogin:()=>{},errorMessage:e=>e.message,avatarSource:u=>u,RequestError};
 function load(file,requires){const exp={};vm.runInNewContext(ts.transpileModule(fs.readFileSync(file,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText,{exports:exp,require:requires,wx,Page:p=>page=p});return exp}
 const commerce=load('miniprogram/services/commerce.ts',()=>({}));load(`miniprogram/pages/${path}/${path}.ts`,p=>p.endsWith('/api')?api:commerce);
 page.setData=(patch,cb)=>{Object.assign(page.data,patch);if(cb)cb()};page.storageKey='member-test';
 return {page,calls,storage,setHandler:f=>handler=f,setPaymentFailure:e=>paymentFailure=e};
}
test('client payment success only queries server and never marks an order paid',async()=>{
 const t=setup();const order={order_no:'N1',payment_method:'wechat',status:'pending'};
 t.setHandler(async p=>p.endsWith('wechat-prepay')?{timeStamp:'1',nonceStr:'n',package:'prepay_id=x',signType:'RSA',paySign:'s'}:{...order,status:'pending'});
 await t.page.payOrder(order);assert.match(t.page.data.notice,/通知确认中/);
 assert.equal(t.calls.length,2);assert.equal(t.calls[1].m,'GET');assert.equal(t.calls.some(c=>/notify|confirm/.test(c.p)),false);
});
test('client cancellation asks server to safely close the original order',async()=>{
 const t=setup();t.setPaymentFailure('requestPayment:fail cancel');t.setHandler(async()=>({}));
 await t.page.payOrder({order_no:'N1',payment_method:'wechat',status:'pending'});
 assert.deepEqual(t.calls.map(c=>c.p),['/orders/N1/wechat-prepay','/orders/N1/cancel']);assert.match(t.page.data.notice,/已取消/);
});
test('uncertain order creation persists and recovers exactly the same request',async()=>{
 const t=setup();let fail=true;t.setHandler(async(p,m,b)=>{if(fail)throw Error('network');return {order_no:'N1',status:'pending'}});
 await assert.rejects(t.page.create({product_id:1,payment_method:'balance'}));const pending=t.storage.get('member-test');assert.ok(pending.request_id);
 fail=false;await t.page.submitPending();assert.equal(t.calls[0].b.request_id,t.calls[1].b.request_id);assert.equal(t.storage.has('member-test'),false);
});
test('server price change requires a new review before any payment',async()=>{
 const t=setup();t.page.data.quote={product:{id:1,name:'常规赛'},pay_amount:2500,payText:'25.00'};t.page.data.balanceEnough=true;t.page.load=async()=>{};
 t.setHandler(async()=>({order_no:'N1',payment_method:'balance',status:'pending',pay_amount:3680}));await t.page.buy();
 assert.equal(t.calls.length,1);assert.equal(t.calls[0].p,'/orders');assert.match(t.page.data.notice,/核对金额/);
});
test('staff scan only previews; confirmation redeems and uncertain failure requires rescan',async()=>{
 const t=setup('staff-tickets');t.page.data.authenticated=true;
 t.setHandler(async p=>{if(p.endsWith('redeem'))throw Error('network');return {id:1,nickname:'会员',member_code:'A1',product_name:'常规赛',status:'unused',pay_amount:2500}});
 await t.page.lookup('NUTS:PAID:'+'a'.repeat(43));assert.equal(t.calls.length,1);assert.equal(t.calls[0].p,'/commerce/tickets/lookup');
 await t.page.redeem();assert.equal(t.calls.length,2);assert.equal(t.page.data.ticket,null);assert.equal(t.page.token,'');assert.match(t.page.data.error,/重新扫码/);
 await t.page.redeem();assert.equal(t.calls.length,2);
});
test('demo and V1 codes never enter the V2 redemption API',async()=>{
 const t=setup('staff-tickets');for(const code of ['NUTS:DEMO:1','NUTS:TICKET:ABCDEF1234','NUTS:PAID:1'])await t.page.lookup(code);
 assert.equal(t.calls.length,0);
});
