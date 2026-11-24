// node --test scripts/test-payment-demo.cjs
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');const vm=require('node:vm');const ts=require('../frontend/node_modules/typescript');
const exportsObject={};vm.runInNewContext(ts.transpileModule(fs.readFileSync('miniprogram/services/payment-demo.ts','utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText,{exports:exportsObject});
const {initialState,quote,purchase,recharge,redeem,money}=exportsObject;
const time='2026-11-25 12:00:00';
test('coupons use specified final prices, choose best applicable one and consume once',()=>{
 let s=initialState();assert.equal(quote(s,'regular').amount,2500);assert.equal(quote(s,'gto').amount,3900);
 s=purchase(s,'regular','wechat',time);assert.equal(s.balance,0);assert.equal(s.tickets[0].amount,2500);assert.equal(quote(s,'regular').amount,3000);
 s=purchase(s,'regular','wechat',time);assert.equal(quote(s,'regular').amount,3680);assert.equal(quote(s,'gto').amount,3900);
 s=purchase(s,'gto','wechat',time);assert.equal(quote(s,'gto').amount,7800);
});
test('recharge gifts and balance deductions stay in integer cents',()=>{
 let s=recharge(initialState(),0,time);assert.equal(s.balance,60000);
 s=purchase(s,'regular','balance',time);assert.equal(s.balance,57500);
 s=recharge(s,1,time);assert.equal(s.balance,187500);assert.equal(money(s.balance),'1,875.00');
});
test('insufficient balance and invalid requests leave original state untouched',()=>{
 const s=initialState();const before=JSON.stringify(s);
 assert.throws(()=>purchase(s,'regular','balance',time),/余额不足/);
 assert.throws(()=>purchase(s,'bad','wechat',time),/请选择赛事/);
 assert.throws(()=>purchase(s,'regular','bad',time),/支付方式/);
 assert.throws(()=>recharge(s,9,time),/充值档位/);assert.equal(JSON.stringify(s),before);
});
test('redemption is single use and rejects unknown tickets',()=>{
 const s=purchase(initialState(),'gto','wechat',time);const used=redeem(s,1,time);
 assert.equal(used.tickets[0].used,true);assert.equal(s.tickets[0].used,false);
 assert.throws(()=>redeem(used,1,time),/已核销/);assert.throws(()=>redeem(used,99,time),/未找到/);
});
test('64 unique tickets have QR assets and overflow cannot debit balance',()=>{
 let s=initialState();for(let i=0;i<64;i++)s=purchase(s,'regular','wechat',time);
 assert.equal(new Set(s.tickets.map(t=>t.id)).size,64);assert.throws(()=>purchase(s,'regular','wechat',time),/64/);
 const qrExports={};vm.runInNewContext(ts.transpileModule(fs.readFileSync('miniprogram/services/payment-demo-qr.ts','utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText,{exports:qrExports});
 assert.equal(qrExports.QR_CODES.length,64);assert.equal(new Set(qrExports.QR_CODES.map(m=>m.join(''))).size,64);
 for(const m of qrExports.QR_CODES){assert.equal(m.length,m[0].length);assert.ok(m.slice(0,4).every(r=>/^0+$/.test(r)));}
});
function pageSetup(){
 let page,modal;const storage=new Map();
 const wx={getStorageSync:k=>storage.get(k),setStorageSync:(k,v)=>storage.set(k,v),showModal:o=>{modal=o},showToast:()=>{},createCanvasContext:()=>({setFillStyle(){},fillRect(){},draw(){}})};
 vm.runInNewContext(ts.transpileModule(fs.readFileSync('miniprogram/pages/payment-demo/payment-demo.ts','utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText,{exports:{},Page:p=>{page=p},wx,require:p=>p.endsWith('payment-demo-qr')?{QR_CODES:Array.from({length:64},()=>['000','010','000'])}:exportsObject});
 page.setData=(patch,cb)=>{Object.assign(page.data,patch);if(cb)cb()};page.onLoad();return {page,modal:()=>modal,storage};
}
test('cancelled payment preserves coupons, balance and orders; rapid tap opens one confirmation',()=>{
 const t=pageSetup();let calls=0;const original=t.page.state; t.page.pay();const first=t.modal();t.page.pay();if(t.modal()===first)calls++;
 first.success({confirm:false});first.complete();assert.equal(calls,1);assert.equal(t.page.state,original);assert.equal(t.page.data.busy,false);assert.equal(t.storage.size,0);
});
test('confirmed purchase persists and can be redeemed through staff preview once',()=>{
 const t=pageSetup();t.page.pay();t.modal().success({confirm:true});t.modal().complete();
 assert.equal(t.storage.size,1);assert.equal(t.page.data.selected.amount,2500);t.page.simulateScan();assert.equal(t.page.data.scanTicket.used,false);
 t.page.confirmRedeem();const confirmation=t.modal();assert.equal(t.page.state.tickets[0].used,false);confirmation.success({confirm:true});confirmation.complete();assert.equal(t.page.data.scanTicket.used,true);
 t.page.confirmRedeem();assert.equal(t.modal(),confirmation);
});
