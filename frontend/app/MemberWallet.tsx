"use client";
import {useEffect, useRef, useState} from "react";
type Row = Record<string, any>;
type Adjustment = {request_id:string; cash_change:number; bonus_change:number; reason:string};
const money = (v:number) => (v/100).toLocaleString('zh-CN', {minimumFractionDigits:2,maximumFractionDigits:2});
function cents(v:string) {
  if (!/^-?\d{1,10}(\.\d{1,2})?$/.test(v)) throw new Error('请输入最多两位小数的金额');
  const [whole,fraction=''] = v.replace('-','').split('.');
  return (Number(whole)*100+Number(fraction.padEnd(2,'0')))*(v.startsWith('-')?-1:1);
}
export default function MemberWallet({userId,api}:{userId:number;api:(path:string,body?:Row)=>Promise<any>}) {
  const [wallet,setWallet]=useState<Row|null>(null), [rows,setRows]=useState<Row[]>([]), [cursor,setCursor]=useState<number|null>(null);
  const [error,setError]=useState(''), [notice,setNotice]=useState(''), [busy,setBusy]=useState(false);
  const [amount,setAmount]=useState(''), [kind,setKind]=useState('cash'), [reason,setReason]=useState('');
  const [confirm,setConfirm]=useState(false), [attempted,setAttempted]=useState(false);
  const pending=useRef<Adjustment|null>(null), submitting=useRef(false);
  const storageKey=`nuts_wallet_adjust_${userId}`;
  async function load() {
    const [w,t]=await Promise.all([api(`/users/${userId}/wallet`),api(`/users/${userId}/wallet/transactions`)]);
    setWallet(w); setRows(t.items); setCursor(t.next_cursor);
  }
  useEffect(() => {
    let live=true;
    try {
      const saved=sessionStorage.getItem(storageKey);
      if (saved) {
        const p=JSON.parse(saved) as Adjustment;
        pending.current=p; setConfirm(true); setAttempted(true);
        setKind(p.cash_change?'cash':'bonus'); setAmount(String((p.cash_change||p.bonus_change)/100)); setReason(p.reason);
        setNotice('有一笔待确认调整，请用原请求重试以核实结果。');
      }
    } catch { setError('无法读取待确认调整记录，请先核对余额流水。'); }
    Promise.all([api(`/users/${userId}/wallet`),api(`/users/${userId}/wallet/transactions`)]).then(([w,t]) => {
      if(live) {setWallet(w);setRows(t.items);setCursor(t.next_cursor);}
    }).catch(e=>{if(live)setError(e.message)});
    return ()=>{live=false};
  },[userId,api,storageKey]);
  async function save() {
    if(submitting.current||!pending.current)return;
    submitting.current=true;setBusy(true);setError('');
    try {
      // Persist before sending, so a refresh after a lost response can reuse the same key.
      sessionStorage.setItem(storageKey,JSON.stringify(pending.current)); setAttempted(true);
      await api(`/users/${userId}/wallet/adjust`,pending.current);
      sessionStorage.removeItem(storageKey);pending.current=null;setConfirm(false);setAttempted(false);setAmount('');setReason('');setNotice('余额已调整，流水已保存');
      try{await load()}catch{setError('调整已成功，资料刷新失败，请重新打开详情')}
    } catch(e) {if([404,409,422].includes((e as Error&{status:number}).status)){sessionStorage.removeItem(storageKey);setAttempted(false)}setError((e as Error).message)}
    finally {submitting.current=false;setBusy(false)}
  }
  function preview(e:React.FormEvent) {
    e.preventDefault();setError('');setNotice('');
    try {
      const value=cents(amount);
      if(!value||!reason.trim())throw new Error('请填写非零金额和调整原因');
      pending.current={request_id:crypto.randomUUID(),cash_change:kind==='cash'?value:0,bonus_change:kind==='bonus'?value:0,reason:reason.trim()};
      setConfirm(true);
    }catch(e){setError((e as Error).message)}
  }
  return <section className="card" aria-label="会员钱包">
    <h3>会员钱包</h3>
    {wallet&&<div className="wallet-summary"><div><span>现金余额</span><strong>¥{money(wallet.cash_balance)}</strong></div><div><span>赠送余额</span><strong>¥{money(wallet.bonus_balance)}</strong></div><div><span>账户合计</span><strong>¥{money(wallet.total_balance)}</strong></div></div>}
    <form className="form-grid" onSubmit={preview}>
      <label>余额类型<select aria-label="余额类型" value={kind} disabled={confirm||busy} onChange={e=>setKind(e.target.value)}><option value="cash">现金余额</option><option value="bonus">赠送余额</option></select></label>
      <label>调整金额（元，负数扣减）<input aria-label="调整金额" required value={amount} disabled={confirm||busy} onChange={e=>setAmount(e.target.value)} inputMode="decimal"/></label>
      <label>调整原因<input aria-label="调整原因" required maxLength={500} value={reason} disabled={confirm||busy} onChange={e=>setReason(e.target.value)}/></label>
      {!confirm&&<button disabled={busy||!wallet}>预览余额调整</button>}
    </form>
    {confirm&&<div><p>确认调整{kind==='cash'?'现金':'赠送'}余额 ¥{amount}？原因：{reason}</p>
      <p className="muted">操作将保存管理员和余额流水。请求失败时请使用原请求重试。</p>
      {!attempted&&<button type="button" className="secondary" disabled={busy} onClick={()=>{pending.current=null;setConfirm(false)}}>返回修改</button>}{' '}
      <button type="button" disabled={busy} onClick={save}>{busy?'提交中…':'确认调整 / 重试原请求'}</button>
    </div>}
    {notice&&<p role="status">{notice}</p>}{error&&<p role="alert" className="error">{error}</p>}
    <h4>余额流水</h4><div className="table-wrap"><table><thead><tr><th>时间</th><th>类型</th><th>现金变动</th><th>赠送变动</th><th>变动后合计</th><th>原因</th><th>操作员 ID</th></tr></thead><tbody>{rows.map(r=><tr key={r.id}>
      <td>{r.created_at?.replace('T',' ')}</td><td>{({manual_adjust:'人工调整',recharge:'充值',recharge_bonus:'充值赠送',ticket_purchase:'门票购买',refund:'退款'} as Row)[r.type]||r.type}</td>
      <td>{money(r.cash_change)}</td><td>{money(r.bonus_change)}</td><td>{money(r.cash_balance_after+r.bonus_balance_after)}</td><td>{r.remark||'—'}</td><td>{r.operated_by||'系统'}</td>
    </tr>)}</tbody></table></div>
    {!rows.length&&<p className="muted">暂无余额流水</p>}
    {cursor&&<button disabled={busy} onClick={async()=>{setBusy(true);try{const t=await api(`/users/${userId}/wallet/transactions?before=${cursor}`);setRows(old=>[...old,...t.items]);setCursor(t.next_cursor)}catch(e){setError((e as Error).message)}finally{setBusy(false)}}}>加载更多流水</button>}
  </section>;
}
