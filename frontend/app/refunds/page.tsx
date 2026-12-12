'use client';
import {useEffect,useState} from 'react';
import AccountWorkspace,{useAccountIO} from '../components/account-workspace';
import {OpsWorkspace,OpsSignIn,OpsPanel,OpsStatus,OpsEmpty,OpsFeedback} from '../components/ops-workspace';
type Order={id:string;state:string;total_kobo:number;created_at?:string;merchant_name?:string;item_name?:string;other_items?:number};
type OrderLine={name:string;quantity:number};
const orderLabel=(o:Order)=>{const date=o.created_at?new Date(o.created_at):null;const title=o.item_name?o.item_name+(o.other_items?' + '+o.other_items+' more':''):o.merchant_name;return [title,'Order '+o.id.slice(0,8),date&&!Number.isNaN(date.valueOf())?new Intl.DateTimeFormat('en-NG',{dateStyle:'medium',timeZone:'Africa/Lagos'}).format(date):null].filter(Boolean).join(' · ')};
type Refund={id:number;order:string;amount_kobo:number;reason:string;state:string;can_review:boolean;earned:Record<string,number>|null};
const money=(n:number)=>new Intl.NumberFormat('en-NG',{style:'currency',currency:'NGN'}).format(n/100);
function Review({row,done}:{row:Refund;done:()=>Promise<void>}){
 const {write}=useAccountIO();
 const [note,setNote]=useState(''),[stock,setStock]=useState('retain'),[amounts,setAmounts]=useState<Record<string,number>>({merchant:0,runner:0,platform:0}),[busy,setBusy]=useState(false),[message,setMessage]=useState('');
 async function act(action:string){setBusy(true);try{await write('/api/v1/refunds/'+row.id+'/','POST',{action,policy_note:note,stock_decision:stock,...(row.earned?{allocations:amounts}:{})});await done()}catch(e){setMessage((e as Error).message)}finally{setBusy(false)}}
 return <details open><summary>Review request</summary><div className="ops-form-secondary"><p>An independent reviewer must approve this request. Existing settlements do not change.</p><label>Reviewed policy decision<input maxLength={300} value={note} onChange={e=>setNote(e.target.value)}/></label><label>Stock disposition<select value={stock} onChange={e=>setStock(e.target.value)}><option value="retain">Retain stock (prepared / delivered goods)</option><option value="restock">Restore stock (full unprepared refund only)</option></select></label>{row.earned&&Object.keys(amounts).map(k=><label key={k}>{k} reversal (NGN)<input type="number" min="0" step="0.01" value={amounts[k]/100} onChange={e=>setAmounts({...amounts,[k]:Math.round(Number(e.target.value)*100)})}/></label>)}<div className="ops-actions"><button className="ops-primary" disabled={busy||!note.trim()} onClick={()=>act('simulate')}>Approve simulated refund</button><button disabled={busy} onClick={()=>act('reject')}>Reject refund</button></div>{message&&<OpsFeedback error>{message}</OpsFeedback>}</div></details>
}
export default function Refunds(){return <AccountWorkspace title="Refunds" path="/refunds" content={RefundsRecords} operational/>}
function RefundsRecords(){
 const {read,write}=useAccountIO();
 const [orders,setOrders]=useState<Order[]>([]),[order,setOrder]=useState(''),[rows,setRows]=useState<Refund[]>([]),[reason,setReason]=useState(''),[amount,setAmount]=useState(0),[message,setMessage]=useState(''),[busy,setBusy]=useState(false),[page,setPage]=useState(1),[next,setNext]=useState(false);
 const [selection,setSelection]=useState<{id:string;lines:OrderLine[]}|null>(null);
 useEffect(()=>{
  if(!order)return;
  let current=true;
  read('/api/v1/orders/'+encodeURIComponent(order)+'/').then(d=>{if(current)setSelection({id:order,lines:Array.isArray(d.lines)?d.lines:[]})}).catch(()=>{});
  return()=>{current=false};
 },[order]);
 const selectedLines=selection?.id===order?selection.lines:[];
 async function load(p=page){const d=await read('/api/v1/refunds/?page='+p);setRows(d.results);setNext(Boolean(d.next))}
 useEffect(()=>{read('/api/v1/orders/').then(d=>{const paid=d.results.filter((o:Order)=>o.state==='paid');setOrders(paid);if(paid.length){setOrder(paid[0].id);setAmount(paid[0].total_kobo)}}).catch(()=>{});load(1).catch(()=>setMessage('Sign in to view refunds.'))},[]);
 async function submit(){setBusy(true);setMessage('');const storage='nestly-refund-'+order;let key=localStorage.getItem(storage);if(!key){key=crypto.randomUUID();localStorage.setItem(storage,key)}try{await write('/api/v1/refunds/','POST',{order,key,reason,amount_kobo:amount});localStorage.removeItem(storage);setReason('');await load(1);setPage(1);setMessage('Refund requested. An independent reviewer will review it.')}catch(e){setMessage((e as Error).message)}finally{setBusy(false)}}
 return <OpsWorkspace path="/refunds" title="Refunds" description="Refunds are simulated. No funds are returned." action={<OpsSignIn/>}>
  {message&&<OpsFeedback>{message}</OpsFeedback>}
  {orders.length>0&&<OpsPanel title="Request a refund">
   <form onSubmit={e=>{e.preventDefault();void submit()}}>
    <div className="ops-fields">
     <label>Paid order<select value={order} onChange={e=>{setOrder(e.target.value);setAmount(orders.find(o=>o.id===e.target.value)!.total_kobo)}}>{orders.map(o=><option key={o.id} value={o.id}>{orderLabel(o)} · {money(o.total_kobo)}</option>)}</select></label>
     <label>Refund amount (NGN)<input type="number" min="0.01" step="0.01" max={(orders.find(o=>o.id===order)?.total_kobo||0)/100} value={amount/100} onChange={e=>setAmount(Math.round(Number(e.target.value)*100))}/></label>
     {selectedLines.length>0&&<div className="ops-wide ops-refund-order"><strong>Items in this order</strong><ul>{selectedLines.map((line,i)=><li key={i}><span>{line.name}</span><span>× {line.quantity}</span></li>)}</ul></div>}
     <label className="ops-wide">Reason<textarea rows={3} maxLength={300} value={reason} onChange={e=>setReason(e.target.value)}/></label>
    </div>
    <button className="ops-primary" disabled={busy||!reason.trim()||amount<=0}>Request refund</button>
   </form>
  </OpsPanel>}
  <OpsPanel title="Refund history & review" actions={<a className="document-link" href="/orders">Your orders</a>}>
   {rows.length===0&&<OpsEmpty>No refund records to display.</OpsEmpty>}
   <ul className="ops-list">{rows.map(r=><li className="ops-row" key={r.id}>
    <div><h3>{money(r.amount_kobo)} <OpsStatus state={r.state}/></h3><p>{orders.some(o=>o.id===r.order)?orderLabel(orders.find(o=>o.id===r.order)!):'Order '+r.order.slice(0,8)} · {r.reason}</p></div>
    <div className="ops-actions">{r.state==='simulated'&&<a className="document-link" href={'/api/v1/refunds/'+r.id+'/receipt.pdf'}>Simulated refund receipt (PDF)</a>}</div>
    {r.state==='requested'&&r.can_review&&<div className="ops-row-wide"><Review row={r} done={load}/></div>}
   </li>)}</ul>
   {(page>1||next)&&<div className="ops-pager"><button disabled={page===1} onClick={async()=>{await load(page-1);setPage(page-1)}}>Previous</button><span>Page {page}</span><button disabled={!next} onClick={async()=>{await load(page+1);setPage(page+1)}}>Next</button></div>}
  </OpsPanel>
 </OpsWorkspace>
}
