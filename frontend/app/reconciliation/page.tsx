'use client';
import {useState,useEffect} from 'react';
import AccountWorkspace,{useAccountIO} from '../components/account-workspace';
import {OpsWorkspace,OpsSignIn,OpsPanel,OpsStatus,OpsEmpty,OpsFeedback} from '../components/ops-workspace';
import {money} from '../lib/money';
const paymentOutcomes:ReadonlyMap<string,string>=new Map([
 ['amount_or_currency_mismatch','Payment amount or currency did not match'],
 ['duplicate_payment_review','Duplicate payment needs review'],
 ['late_payment_review','Late payment needs review'],
]);
const eventMoney=(value:number,currency:string)=>currency==='NGN'?money(value):currency+' '+new Intl.NumberFormat('en-NG',{minimumFractionDigits:2,maximumFractionDigits:2}).format(value/100);
type Campus={slug:string;name:string};
type Report={summary:{state:string;count:number;amount_kobo:number}[];review_count:number;review_events:{event_id:string;amount_kobo:number;currency:string;outcome:string}[]};
export default function Reconciliation(){return <AccountWorkspace title="Payment reconciliation" path="/reconciliation" content={ReconciliationRecords} operational/>}
function ReconciliationRecords(){
 const {read,write}=useAccountIO();
 const [campuses,setCampuses]=useState<Campus[]>([]),[campus,setCampus]=useState(''),[report,setReport]=useState<Report|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 useEffect(()=>{read('/api/v1/campuses/').then(d=>setCampuses(d.results)).catch(e=>setError(e.message))},[]);
 async function load(){setError('');setBusy(true);setReport(null);try{setReport(await read('/api/v1/campuses/'+encodeURIComponent(campus)+'/reconciliation/'))}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
 return <OpsWorkspace path="/reconciliation" title="Payment reconciliation" description="Payment totals, not settled cash." action={<OpsSignIn/>}>
  <OpsPanel title="Campus report">
   <form className="ops-controls" onSubmit={e=>{e.preventDefault();void load()}}>
    <div className="ops-field"><label htmlFor="report-campus">Campus</label><select id="report-campus" value={campus} disabled={busy} onChange={e=>{setCampus(e.target.value);setReport(null);setError('')}}>
     <option value="">Choose campus</option>{campuses.map(c=><option key={c.slug} value={c.slug}>{c.name}</option>)}
    </select></div>
    <button className="ops-primary" disabled={!campus||busy}>Load report</button>
   </form>
  </OpsPanel>
  {busy&&<OpsFeedback>Loading reconciliation report…</OpsFeedback>}
  {error&&<OpsFeedback error>{error}</OpsFeedback>}
  {report&&<>
   <OpsPanel title="Payment summary">
    <div className="ops-grid">{report.summary.map(s=><div key={s.state} className="ops-stat"><OpsStatus state={s.state}/><strong>{money(s.amount_kobo)}</strong><span>{s.count} {s.count===1?'payment':'payments'}</span></div>)}</div>
    {report.summary.length===0&&<OpsEmpty>No payments to summarize.</OpsEmpty>}
   </OpsPanel>
   <OpsPanel title={`Review queue (${report.review_count})`}>
    {report.review_events.length===0&&<OpsEmpty>No payment events need review.</OpsEmpty>}
    <ul className="ops-list">{report.review_events.map(e=><li className="ops-row" key={e.event_id}><div><h3>{paymentOutcomes.get(e.outcome)??'Payment event needs review'}</h3><p>Event {e.event_id}</p></div><strong className="ops-data-number">{eventMoney(e.amount_kobo,e.currency)}</strong></li>)}</ul>
   </OpsPanel>
  </>}
 </OpsWorkspace>
}
