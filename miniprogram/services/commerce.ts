export const money=(cents:number)=>(cents/100).toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g,',');
export const dateLabel=(value:string|null)=>value?value.replace('T',' ').slice(0,19):'—';
export const labels:{[key:string]:string}={pending:'待支付',paid:'已支付',cancelled:'已取消',expired:'已过期',refunding:'退款中',refunded:'已退款',unused:'待使用',used:'已使用',locked:'使用中',redeemed:'已核销'};
export interface Wallet {cash_balance:number;bonus_balance:number;total_balance:number}
export interface Product {id:number;name:string;price:number;event_type:string}
export interface Plan {id:number;name:string;pay_amount:number;bonus_amount:number}
export interface Coupon {id:number;name:string;fixed_pay_price:number;status:string;applicable_event_type:string;expired_at:string|null}
export interface Quote {product:Product;coupons:Coupon[];coupon_id:number|null;original_amount:number;discount_amount:number;pay_amount:number}
export interface Order {id:number;order_no:string;product_name:string;pay_amount:number;status:string;payment_method:string;order_type:string;created_at:string;paid_at:string|null;ticket_id:number|null;cash_paid:number;bonus_paid:number;bonus_amount:number;coupon_id:number|null;coupon_name:string|null;original_amount:number;discount_amount:number}
export interface Ticket {id:number;ticket_no:string;product_name:string;status:string;purchased_at:string|null;redeemed_at:string|null;qr_matrix?:boolean[][];pay_amount:number}
export interface Transaction {id:number;type:string;cash_change:number;bonus_change:number;cash_balance_after:number;bonus_balance_after:number;created_at:string;remark:string}
export interface List<T>{items:T[];next_cursor:number|null}
export interface PendingOrder {request_id:string;product_id?:number;recharge_plan_id?:number;payment_method:'balance'|'wechat'}
export const decorateOrder=(o:Order)=>({...o,amountText:money(o.pay_amount),originalText:money(o.original_amount),discountText:money(o.discount_amount),bonusText:money(o.bonus_amount),dateText:dateLabel(o.created_at),statusText:labels[o.status]||o.status});
export const decorateTicket=(t:Ticket)=>({...t,amountText:money(t.pay_amount),dateText:dateLabel(t.purchased_at),redeemedText:dateLabel(t.redeemed_at),statusText:labels[t.status]||t.status});
