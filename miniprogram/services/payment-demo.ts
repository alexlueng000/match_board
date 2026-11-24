// Deliberately isolated from member tokens, rewards and all production APIs.
export const STORAGE_KEY = 'nuts_payment_demo_v1';
export const EVENTS = [
 {id:'regular',name:'常规赛',price:3680},
 {id:'gto',name:'GTO 赛事',price:7800}
];
export const COUPONS = [
 {id:'regular50',event:'regular',name:'常规赛五折券',price:2500},
 {id:'regular60',event:'regular',name:'常规赛六折券',price:3000},
 {id:'gto50',event:'gto',name:'GTO 五折券',price:3900}
];
export const PLANS = [{pay:50000,gift:10000},{pay:100000,gift:30000}];
export interface Ticket {id:number;event:string;name:string;amount:number;coupon:string;method:string;time:string;used:boolean;usedAt:string}
export interface DemoState {balance:number;coupons:string[];tickets:Ticket[];ledger:{title:string;amount:number;time:string}[]}
export function initialState():DemoState{return {balance:0,coupons:COUPONS.map(c=>c.id),tickets:[],ledger:[]}}
export function money(cents:number){return (cents/100).toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g,',')}
export function quote(state:DemoState,eventId:string){
 const event=EVENTS.find(e=>e.id===eventId);if(!event)throw new Error('请选择赛事');
 const coupon=COUPONS.filter(c=>c.event===eventId&&state.coupons.includes(c.id)).sort((a,b)=>a.price-b.price)[0];
 return {event,coupon,amount:coupon?coupon.price:event.price};
}
export function recharge(state:DemoState,index:number,time:string):DemoState{
 const plan=PLANS[index];if(!plan)throw new Error('请选择充值档位');
 return {...state,balance:state.balance+plan.pay+plan.gift,ledger:[{title:`充值 ${money(plan.pay)}，赠送 ${money(plan.gift)}`,amount:plan.pay+plan.gift,time},...state.ledger]};
}
export function purchase(state:DemoState,eventId:string,method:string,time:string):DemoState{
 if(method!=='balance'&&method!=='wechat')throw new Error('请选择支付方式');
 if(state.tickets.length>=64)throw new Error('本轮演示已满 64 张，请重置后继续');
 const q=quote(state,eventId);
 if(method==='balance'&&state.balance<q.amount)throw new Error('余额不足，请先充值或选择微信单次支付');
 const ticket:Ticket={id:state.tickets.length+1,event:eventId,name:q.event.name,amount:q.amount,coupon:q.coupon?q.coupon.name:'无优惠券',method:method==='balance'?'余额支付':'微信支付（模拟）',time,used:false,usedAt:''};
 return {...state,balance:state.balance-(method==='balance'?q.amount:0),coupons:state.coupons.filter(c=>c!==q.coupon?.id),tickets:[ticket,...state.tickets],ledger:[{title:`${ticket.name} · ${ticket.method}`,amount:-q.amount,time},...state.ledger]};
}
export function redeem(state:DemoState,id:number,time:string):DemoState{
 const ticket=state.tickets.find(t=>t.id===id);if(!ticket)throw new Error('未找到本机演示门票');if(ticket.used)throw new Error('该门票已核销，请勿重复使用');
 return {...state,tickets:state.tickets.map(t=>t.id===id?{...t,used:true,usedAt:time}:t)};
}
