import {STORAGE_KEY,EVENTS,COUPONS,PLANS,DemoState,Ticket,initialState,money,quote,recharge,purchase,redeem} from '../../services/payment-demo';
import {QR_CODES} from '../../services/payment-demo-qr';
function now(){const d=new Date(Date.now()+8*3600000);return d.toISOString().slice(0,19).replace('T',' ')}
Page({
 data:{tab:'buy',eventId:'regular',method:'wechat',plan:0,busy:false,error:'',balance:'0.00',events:EVENTS.map(e=>({...e,priceText:money(e.price)})),plans:PLANS.map(p=>({pay:money(p.pay),gift:money(p.gift),total:money(p.pay+p.gift)})),coupons:[] as {id:string;name:string;price:string}[],tickets:[] as (Ticket&{amountText:string})[],ledger:[] as {title:string;amountText:string;time:string}[],amount:'0.00',original:'0.00',saving:'0.00',couponName:'',selected:null as (Ticket&{amountText:string})|null,scanTicket:null as (Ticket&{amountText:string})|null},
 state:initialState(),
 onLoad(){this.state=(wx.getStorageSync(STORAGE_KEY) as DemoState)||initialState();this.refresh()},
 refresh(){const q=quote(this.state,this.data.eventId);this.setData({balance:money(this.state.balance),coupons:COUPONS.filter(c=>this.state.coupons.includes(c.id)).map(c=>({id:c.id,name:c.name,price:money(c.price)})),tickets:this.state.tickets.map(t=>({...t,amountText:money(t.amount)})),ledger:this.state.ledger.map(l=>({...l,amountText:(l.amount>0?'+':'')+money(l.amount)})),amount:money(q.amount),original:money(q.event.price),saving:money(q.event.price-q.amount),couponName:q.coupon?q.coupon.name:'暂无可用券，按原价支付'})},
 commit(state:DemoState){wx.setStorageSync(STORAGE_KEY,state);this.state=state;this.refresh()},
 tab(e:WechatMiniprogram.TouchEvent){this.setData({tab:e.currentTarget.dataset.id,error:''})},
 event(e:WechatMiniprogram.TouchEvent){this.setData({eventId:e.currentTarget.dataset.id});this.refresh()},
 method(e:WechatMiniprogram.TouchEvent){this.setData({method:e.currentTarget.dataset.id})},
 plan(e:WechatMiniprogram.TouchEvent){this.setData({plan:Number(e.currentTarget.dataset.index)})},
 pay(){
  if(this.data.busy)return;this.setData({busy:true,error:''});
  const event=this.data.eventId,method=this.data.method,amount=this.data.amount;
  wx.showModal({title:'模拟支付确认',content:`${method==='balance'?'扣除演示余额':'模拟微信支付'} ¥${amount}，不产生真实扣款。`,success:r=>{if(!r.confirm)return;try{this.commit(purchase(this.state,event,method,now()));this.setData({tab:'tickets'});this.openTicket(this.state.tickets[0].id)}catch(e){this.setData({error:(e as Error).message})}},complete:()=>this.setData({busy:false})});
 },
 topup(){if(this.data.busy)return;const plan=this.data.plan;this.setData({busy:true,error:''});wx.showModal({title:'模拟充值',content:`模拟支付 ¥${this.data.plans[plan].pay}，到账 ¥${this.data.plans[plan].total}，不产生真实扣款。`,success:r=>{if(r.confirm){try{this.commit(recharge(this.state,plan,now()));wx.showToast({title:'演示余额已到账'})}catch(e){this.setData({error:(e as Error).message})}}},complete:()=>this.setData({busy:false})})},
 open(e:WechatMiniprogram.TouchEvent){this.openTicket(Number(e.currentTarget.dataset.id))},
 openTicket(id:number){const t=this.state.tickets.find(t=>t.id===id);if(!t)return;this.setData({selected:{...t,amountText:money(t.amount)}},()=>{if(t.used)return;const matrix=QR_CODES[t.id-1],size=240,cell=Math.floor(size/matrix.length),offset=Math.floor((size-cell*matrix.length)/2),ctx=wx.createCanvasContext('demo-qr',this);ctx.setFillStyle('#fff');ctx.fillRect(0,0,size,size);ctx.setFillStyle('#000');matrix.forEach((row,y)=>row.split('').forEach((v,x)=>{if(v==='1')ctx.fillRect(offset+x*cell,offset+y*cell,cell,cell)}));ctx.draw()})},
 close(){this.setData({selected:null})},
 preview(id:number){const t=this.state.tickets.find(t=>t.id===id);if(!t){this.setData({error:'未找到本机演示门票'});return}this.setData({tab:'staff',selected:null,scanTicket:{...t,amountText:money(t.amount)},error:''})},
 simulateScan(){if(this.data.selected)this.preview(this.data.selected.id)},
 scan(){wx.scanCode({onlyFromCamera:false,success:r=>{const match=/^NUTS:DEMO:([1-9][0-9]?)$/.exec(r.result);if(!match){this.setData({error:'仅支持支付 Demo 二维码，正式门票请使用门店管理'});return}this.preview(Number(match[1]))},fail:r=>{if(!r.errMsg.includes('cancel'))this.setData({error:'扫码失败，请重试'})}})},
 confirmRedeem(){const t=this.data.scanTicket;if(!t||t.used||this.data.busy)return;this.setData({busy:true});wx.showModal({title:'确认核销演示门票',content:`${t.name} · DEMO-${t.id}，核销后不可重复使用。`,success:r=>{if(!r.confirm)return;try{this.commit(redeem(this.state,t.id,now()));this.preview(t.id);wx.showToast({title:'演示核销成功'})}catch(e){this.setData({error:(e as Error).message})}},complete:()=>this.setData({busy:false})})},
 reset(){wx.showModal({title:'重置演示数据',content:'清空本机演示余额、订单和流水，恢复三张体验券。',success:r=>{if(r.confirm){this.commit(initialState());this.setData({selected:null,scanTicket:null,error:''})}}})}
});
