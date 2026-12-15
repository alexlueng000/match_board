import {request,loggedIn,goLogin,errorMessage,Member,RequestError} from '../../services/api';
import {money,labels,dateLabel,Wallet,Product,Plan,Coupon,Quote,Order,Ticket,Transaction,List,PendingOrder,decorateOrder,decorateTicket} from '../../services/commerce';
const confirm=(title:string,content:string)=>new Promise<boolean>((resolve,reject)=>wx.showModal({title,content,success:r=>resolve(r.confirm),fail:reject}));
Page({
 data:{tab:'buy',busy:false,error:'',notice:'',hasLogin:false,wechatEnabled:false,cash:'0.00',bonus:'0.00',total:'0.00',totalCents:0,balanceEnough:false,method:'balance',
  tabs:[{id:'buy',name:'购票'},{id:'recharge',name:'充值'},{id:'coupons',name:'优惠券'},{id:'tickets',name:'门票'},{id:'orders',name:'订单'}],
  products:[] as (Product&{priceText:string})[],plans:[] as (Plan&{payText:string;bonusText:string;totalText:string})[],coupons:[] as (Coupon&{priceText:string;statusText:string;expiresText:string})[],
  orders:[] as ReturnType<typeof decorateOrder>[],tickets:[] as ReturnType<typeof decorateTicket>[],transactions:[] as (Transaction&{cashText:string;bonusText:string;dateText:string})[],
  quote:null as (Quote&{originalText:string;discountText:string;payText:string;couponName:string})|null,
  ordersCursor:null as number|null,ticketsCursor:null as number|null,transactionsCursor:null as number|null,ticketStatus:'unused',recoverable:false},
 storageKey:'',pending:null as PendingOrder|null,
 onLoad(options:{tab?:string}){if(this.data.tabs.some(t=>t.id===options.tab))this.setData({tab:options.tab})},
 onShow(){if(!this.data.busy)this.load()},
 onPullDownRefresh(){this.load().finally(()=>wx.stopPullDownRefresh())},
 async load(){
  this.setData({hasLogin:loggedIn()});if(!loggedIn())return;
  try{
   const member=await request<Member>('/me');this.storageKey='nuts_checkout_'+member.member_code;
   this.pending=(wx.getStorageSync(this.storageKey) as PendingOrder)||null;this.setData({recoverable:!!this.pending});
   const [wallet,products,plans,coupons,options,orders,tickets,transactions]=await Promise.all([
    request<Wallet>('/wallet'),request<Product[]>('/products'),request<Plan[]>('/recharge-plans'),request<Coupon[]>('/coupons'),request<{wechat_enabled:boolean}>('/payment-options'),
    request<List<Order>>('/orders'),request<List<Ticket>>('/tickets?status='+this.data.ticketStatus),request<List<Transaction>>('/wallet/transactions')]);
   this.setData({cash:money(wallet.cash_balance),bonus:money(wallet.bonus_balance),total:money(wallet.total_balance),totalCents:wallet.total_balance,balanceEnough:!this.data.quote||wallet.total_balance>=this.data.quote.pay_amount,wechatEnabled:options.wechat_enabled,
    products:products.map(p=>({...p,priceText:money(p.price)})),plans:plans.map(p=>({...p,payText:money(p.pay_amount),bonusText:money(p.bonus_amount),totalText:money(p.pay_amount+p.bonus_amount)})),
    coupons:coupons.map(c=>({...c,priceText:money(c.fixed_pay_price),statusText:labels[c.status]||c.status,expiresText:c.expired_at?dateLabel(c.expired_at):'未设置到期时间'})),
    orders:orders.items.map(decorateOrder),ordersCursor:orders.next_cursor,tickets:tickets.items.map(decorateTicket),ticketsCursor:tickets.next_cursor,
    transactions:transactions.items.map(t=>({...t,cashText:money(t.cash_change),bonusText:money(t.bonus_change),dateText:dateLabel(t.created_at)})),transactionsCursor:transactions.next_cursor});
  }catch(e){this.setData({error:errorMessage(e),hasLogin:loggedIn()})}
 },
 login:goLogin,
 tab(e:WechatMiniprogram.TouchEvent){if(!this.data.busy)this.setData({tab:e.currentTarget.dataset.id,error:''})},
 method(e:WechatMiniprogram.TouchEvent){if(e.currentTarget.dataset.id==='balance'&&!this.data.balanceEnough)return;if(!this.data.busy)this.setData({method:e.currentTarget.dataset.id})},
 async choose(e:WechatMiniprogram.TouchEvent){if(this.data.busy)return;this.setData({busy:true,error:''});try{const q=await request<Quote>('/products/'+e.currentTarget.dataset.id+'/quote');this.setData({quote:{...q,originalText:money(q.original_amount),discountText:money(q.discount_amount),payText:money(q.pay_amount),couponName:q.coupons.find(c=>c.id===q.coupon_id)?.name||'无可用优惠券'},balanceEnough:this.data.totalCents>=q.pay_amount,method:this.data.totalCents>=q.pay_amount?'balance':'wechat'})}catch(e){this.setData({error:errorMessage(e)})}finally{this.setData({busy:false})}},
 closeQuote(){if(!this.data.busy)this.setData({quote:null})},
 async create(body:Omit<PendingOrder,'request_id'>){
  if(this.pending)throw new Error('有一笔下单结果待确认，请先恢复原请求');
  const random=await new Promise<string>((resolve,reject)=>wx.getRandomValues({length:16,success:r=>resolve(Array.from(new Uint8Array(r.randomValues)).map(v=>v.toString(16).padStart(2,'0')).join('')),fail:reject}));
  this.pending={...body,request_id:random};wx.setStorageSync(this.storageKey,this.pending);this.setData({recoverable:true});
  return this.submitPending();
 },
 async submitPending(){
  if(!this.pending)throw new Error('没有待恢复请求');
  let order:Order;
  try{order=await request<Order>('/orders','POST',this.pending)}catch(e){
   if(e instanceof RequestError&&[404,422,503].includes(e.statusCode)){wx.removeStorageSync(this.storageKey);this.pending=null;this.setData({recoverable:false})}
   throw e;
  }
  wx.removeStorageSync(this.storageKey);this.pending=null;this.setData({recoverable:false,quote:null,tab:'orders'});
  return order;
 },
 async recover(){if(this.data.busy)return;this.setData({busy:true,error:''});try{await this.submitPending();await this.load();this.setData({notice:'原订单已恢复，请在订单列表继续支付'})}catch(e){this.setData({error:errorMessage(e)})}finally{this.setData({busy:false})}},
 async buy(){if(this.data.busy||!this.data.quote)return;this.setData({busy:true,error:'',notice:''});try{
  const method=this.data.method as 'balance'|'wechat';
  if(method==='balance'&&!this.data.balanceEnough)throw new Error('余额不足，请先充值或使用微信支付');
  if(method==='wechat'&&!this.data.wechatEnabled)throw new Error('微信支付暂未开放');
  if(!await confirm('确认购票',this.data.quote.product.name+' · 实付 ¥'+this.data.quote.payText+'，最终金额以服务端订单为准。'))return;
  const expected=this.data.quote.pay_amount;
  const order=await this.create({product_id:this.data.quote.product.id,payment_method:method});
  if(order.pay_amount!==expected){this.setData({notice:'优惠或价格已变化，请在订单列表核对金额后继续支付'});return}
  await this.payOrder(order);
 }catch(e){this.setData({error:errorMessage(e)})}finally{await this.load();this.setData({busy:false})}},
 async recharge(e:WechatMiniprogram.TouchEvent){if(this.data.busy)return;this.setData({busy:true,error:'',notice:''});try{
  if(!this.data.wechatEnabled)throw new Error('微信支付暂未开放');
  const plan=this.data.plans.find(p=>p.id===Number(e.currentTarget.dataset.id));if(!plan)return;
  if(!await confirm('确认充值','微信支付 ¥'+plan.payText+'，现金到账 ¥'+plan.payText+'，赠送 ¥'+plan.bonusText))return;
  const order=await this.create({recharge_plan_id:plan.id,payment_method:'wechat'});
  if(order.pay_amount!==plan.pay_amount||order.bonus_amount!==plan.bonus_amount){this.setData({notice:'充值档位已变化，请在订单列表核对后继续支付'});return}
  await this.payOrder(order);
 }catch(e){this.setData({error:errorMessage(e)})}finally{await this.load();this.setData({busy:false})}},
 async payOrder(order:Order){
  if(order.status!=='pending'){this.setData({notice:'订单状态：'+(labels[order.status]||order.status)});return}
  if(order.payment_method==='balance'){
   const paid=await request<Order>('/orders/'+order.order_no+'/balance-pay','POST',{});
   this.setData({notice:'支付成功，门票已生成',tab:'tickets',ticketStatus:'unused'});
   if(paid.ticket_id)wx.navigateTo({url:'/pages/ticket-detail/ticket-detail?id='+paid.ticket_id});return;
  }
  const parameters=await request<WechatMiniprogram.RequestPaymentOption>('/orders/'+order.order_no+'/wechat-prepay','POST',{});
  try{await new Promise<void>((resolve,reject)=>wx.requestPayment({...parameters,success:()=>resolve(),fail:reject}))}
  catch(e){const err=e as {errMsg?:string;errCode?:number;message?:string};console.error('[wechat-payment] requestPayment failed',{errMsg:err.errMsg||err.message||'未知错误',errCode:err.errCode});if(err.errMsg?.includes('cancel')){await request('/orders/'+order.order_no+'/cancel','POST',{});this.setData({notice:'支付已取消'});return}throw new Error('支付结果待确认，请查询原订单，请勿重复下单')}
  // Client success never confirms payment or credits the wallet.
  const fresh=await request<Order>('/orders/'+order.order_no);
  this.setData({notice:fresh.status==='paid'?'服务端已确认支付成功':'支付通知确认中，请刷新订单查看',tab:'orders'});
 },
 async continuePay(e:WechatMiniprogram.TouchEvent){if(this.data.busy)return;const order=this.data.orders.find(o=>o.order_no===e.currentTarget.dataset.number);if(!order)return;this.setData({busy:true,error:''});try{if(await confirm('继续支付',order.product_name+' · ¥'+order.amountText))await this.payOrder(order)}catch(e){this.setData({error:errorMessage(e)})}finally{await this.load();this.setData({busy:false})}},
 async cancel(e:WechatMiniprogram.TouchEvent){if(this.data.busy)return;this.setData({busy:true,error:''});try{if(await confirm('取消订单','确认取消该待支付订单？优惠券将在订单安全关闭后释放。'))await request('/orders/'+e.currentTarget.dataset.number+'/cancel','POST',{})}catch(e){this.setData({error:errorMessage(e)})}finally{await this.load();this.setData({busy:false})}},
 async filterTickets(e:WechatMiniprogram.TouchEvent){if(this.data.busy)return;this.setData({ticketStatus:e.currentTarget.dataset.status});await this.load()},
 openTicket(e:WechatMiniprogram.TouchEvent){wx.navigateTo({url:'/pages/ticket-detail/ticket-detail?id='+e.currentTarget.dataset.id})},
 async more(e:WechatMiniprogram.TouchEvent){if(this.data.busy)return;const type=e.currentTarget.dataset.type;this.setData({busy:true,error:''});try{
  if(type==='orders'&&this.data.ordersCursor){const r=await request<List<Order>>('/orders?before='+this.data.ordersCursor);this.setData({orders:[...this.data.orders,...r.items.map(decorateOrder)],ordersCursor:r.next_cursor})}
  if(type==='tickets'&&this.data.ticketsCursor){const r=await request<List<Ticket>>('/tickets?status='+this.data.ticketStatus+'&before='+this.data.ticketsCursor);this.setData({tickets:[...this.data.tickets,...r.items.map(decorateTicket)],ticketsCursor:r.next_cursor})}
  if(type==='transactions'&&this.data.transactionsCursor){const r=await request<List<Transaction>>('/wallet/transactions?before='+this.data.transactionsCursor);this.setData({transactions:[...this.data.transactions,...r.items.map(t=>({...t,cashText:money(t.cash_change),bonusText:money(t.bonus_change),dateText:dateLabel(t.created_at)}))],transactionsCursor:r.next_cursor})}
 }catch(e){this.setData({error:errorMessage(e)})}finally{this.setData({busy:false})}}
});
