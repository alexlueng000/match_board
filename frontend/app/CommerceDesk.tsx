"use client";
import {useCallback,useEffect,useRef,useState} from 'react';
import PlayerSelect from './PlayerSelect';
type Row=Record<string,any>;
type Player={id:number;nickname:string;member_code:string};
const money=(v:number)=>(v/100).toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2});
const date=(v:string|null)=>v?v.replace('T',' ').slice(0,19):'—';
const labels:Row={pending:'待支付',paid:'已支付',cancelled:'已取消',expired:'已过期',refunding:'退款中',refunded:'已退款',unused:'待使用',locked:'锁定中',used:'已使用',redeemed:'已核销'};
const kinds=[['recharge','充值订单'],['ticket','门票订单'],['tickets','电子门票'],['coupons','优惠券']];
export default function CommerceDesk({api,players,userId}:{api:(path:string,body?:Row)=>Promise<any>;players:Player[];userId?:number}){
 const [tab,setTab]=useState('recharge'),[status,setStatus]=useState(''),[rows,setRows]=useState<Row[]>([]),[cursor,setCursor]=useState<number|null>(null),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false);
 const [issuing,setIssuing]=useState<Row|null>(null),[cancelling,setCancelling]=useState<Row|null>(null),[cancelReason,setCancelReason]=useState('');
 const submitting=useRef(false),sequence=useRef(0);
 const storageKey='nuts_coupon_issue_pending';
 const path=useCallback((before?:number|null)=>{
  const params=new URLSearchParams();if(status)params.set('status',status);if(userId)params.set('user_id',String(userId));if(before)params.set('before',String(before));
  const resource=tab==='recharge'||tab==='ticket'?'orders':tab;if(resource==='orders')params.set('order_type',tab);
  return '/commerce/'+resource+'?'+params.toString();
 },[tab,status,userId]);
 const load=useCallback(async()=>{const version=++sequence.current;setError('');try{const r=await api(path());if(version===sequence.current){setRows(r.items);setCursor(r.next_cursor)}}catch(e){if(version===sequence.current)setError((e as Error).message)}},[api,path]);
 useEffect(()=>{setRows([]);load();return()=>{sequence.current++}},[load]);
 useEffect(()=>{try{const pending=sessionStorage.getItem(storageKey);if(pending)setIssuing(JSON.parse(pending))}catch{setError('无法读取待确认发券，请核对发放记录')}},[]);
 async function issue(){if(submitting.current||!issuing)return;submitting.current=true;setBusy(true);setError('');try{sessionStorage.setItem(storageKey,JSON.stringify(issuing));await api('/commerce/coupons',issuing);sessionStorage.removeItem(storageKey);setIssuing(null);setNotice('优惠券已发放');await load()}catch(e){setError((e as Error).message)}finally{submitting.current=false;setBusy(false)}}
 async function cancel(){if(submitting.current||!cancelling||!cancelReason.trim())return;submitting.current=true;setBusy(true);setError('');try{await api('/commerce/coupons/'+cancelling.id+'/cancel',{reason:cancelReason.trim()});setCancelling(null);setCancelReason('');setNotice('优惠券已撤销');await load()}catch(e){setError((e as Error).message)}finally{submitting.current=false;setBusy(false)}}
 const isOrder=tab==='recharge'||tab==='ticket';
 return <section className="card" aria-label="交易管理">
  <div className="card-heading"><h2>{userId?'该会员交易记录':'交易管理'}</h2><button className="secondary" disabled={busy} onClick={load}>刷新</button></div>
  <div className="toolbar commerce-tabs">{kinds.map(([id,name])=><button key={id} aria-pressed={tab===id} className={tab===id?'selected':'secondary'} disabled={busy} onClick={()=>{setTab(id);setStatus('')}}>{name}</button>)}</div>
  <label>状态筛选<select aria-label="交易状态筛选" value={status} onChange={e=>setStatus(e.target.value)} disabled={busy}><option value="">全部</option>{(isOrder?['pending','paid','cancelled','expired','refunding','refunded']:tab==='tickets'?['unused','redeemed','expired','cancelled']:['unused','locked','used','expired','cancelled']).map(s=><option key={s} value={s}>{labels[s]}</option>)}</select></label>
  <p className="muted">金额单位为元；现金和赠送余额独立记账。退款规则待确认，执行入口暂未开放。</p>
  {notice&&<p role="status">{notice}</p>}{error&&<p role="alert" className="error">{error}</p>}
  <div className="table-wrap"><table><thead><tr><th>编号</th><th>会员</th><th>名称</th><th>状态</th>{isOrder?<><th>原价</th><th>优惠券</th><th>优惠</th><th>实付</th><th>{tab==='recharge'?'赠送金额':'支付方式'}</th><th>微信交易号</th><th>支付时间</th></>:tab==='tickets'?<><th>购买时间</th><th>核销时间</th><th>核销人员</th></>:<><th>指定实付</th><th>发放时间</th><th>原因</th><th>操作</th></>}</tr></thead><tbody>{rows.map(r=><tr key={r.id}>
   <td>{r.order_no||r.ticket_no||'#'+r.id}</td><td>{r.nickname}<br/>{r.member_code}</td><td>{r.product_name||r.name}</td><td>{labels[r.status]||r.status}</td>
   {isOrder?<><td>{money(r.original_amount)}</td><td>{r.coupon_name||'—'}</td><td>{money(r.discount_amount)}</td><td>{money(r.pay_amount)}</td><td>{tab==='recharge'?money(r.bonus_amount):r.payment_method==='balance'?'余额':'微信'}</td><td>{r.wechat_transaction_id||'—'}</td><td>{date(r.paid_at)}</td></>:tab==='tickets'?<><td>{date(r.purchased_at)}</td><td>{date(r.redeemed_at)}</td><td>{r.redeemed_by_name||'—'}</td></>:<><td>{money(r.fixed_pay_price)}</td><td>{date(r.issued_at)}</td><td>{r.remark||'—'}</td><td>{r.status==='unused'&&<button className="secondary" disabled={busy} onClick={()=>{setCancelling(r);setCancelReason('')}}>撤销</button>}</td></>}
  </tr>)}</tbody></table></div>
  {!rows.length&&<p className="muted">暂无对应交易记录</p>}
  {cursor&&<button disabled={busy} onClick={async()=>{setBusy(true);try{const r=await api(path(cursor));setRows(old=>[...old,...r.items]);setCursor(r.next_cursor)}catch(e){setError((e as Error).message)}finally{setBusy(false)}}}>加载更多记录</button>}
  {tab==='coupons'&&<><h3>人工发放优惠券</h3><form className="form-grid" onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget),uid=userId||Number(f.get('user_id')),reason=String(f.get('reason')||'').trim();if(!uid||!reason)return;setIssuing({user_id:uid,coupon_type:String(f.get('coupon_type')),reason,request_id:crypto.randomUUID()})}}>
   {!userId&&<PlayerSelect name="user_id" label="领取会员" players={players}/>}
   <label>优惠券<select name="coupon_type" required disabled={busy||!!issuing}><option value="REGULAR_50_OFF">常规赛五折券 · 实付25.00</option><option value="REGULAR_60_OFF">常规赛六折券 · 实付30.00</option><option value="GTO_50_OFF">GTO五折券 · 实付39.00</option></select></label>
   <label>发放原因<input name="reason" required maxLength={500} disabled={busy||!!issuing}/></label><button disabled={busy||!!issuing}>预览发放</button>
  </form></>}
  {issuing&&<div role="dialog" aria-label="确认发放优惠券"><p>确认向会员编号 {issuing.user_id} 发放 {issuing.coupon_type}？原因：{issuing.reason}</p><button disabled={busy} onClick={issue}>确认发放 / 重试原请求</button>{!sessionStorage.getItem(storageKey)&&<button className="secondary" disabled={busy} onClick={()=>setIssuing(null)}>返回修改</button>}</div>}
  {cancelling&&<div role="dialog" aria-label="撤销优惠券"><p>确认撤销 {cancelling.nickname} 的 {cancelling.name}？</p><label>撤销原因<input value={cancelReason} maxLength={500} disabled={busy} onChange={e=>setCancelReason(e.target.value)}/></label><button disabled={busy||!cancelReason.trim()} onClick={cancel}>确认撤销</button><button className="secondary" disabled={busy} onClick={()=>setCancelling(null)}>返回</button></div>}
 </section>;
}
