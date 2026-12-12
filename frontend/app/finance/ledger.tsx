'use client';
import {useEffect,useState} from 'react';
import {useAccountIO} from '../components/account-workspace';
import {OpsPanel,OpsStatus,OpsEmpty,OpsFeedback} from '../components/ops-workspace';
type Snapshot={balanced:boolean;postings:number;discrepancy_count:number;balances:Record<string,number>;discrepancies:{reference:string;kind:string}[];scheduled_runs:{kind:string;key:string;state:string;attempts:number;last_error:string}[];reviews:{reference:string;note:string}[]};
export default function Ledger({campus}:{campus:string}){
 const {read,write}=useAccountIO();
 const [data,setData]=useState<Snapshot|null>(null),[message,setMessage]=useState(''),[busy,setBusy]=useState(false),[note,setNote]=useState('');
 async function action(body:object){setBusy(true);try{await write('/api/v1/campuses/'+campus+'/ledger/','POST',body);await load();setMessage('Recorded. Discrepancies remain open until corrected.')}catch(e){setMessage((e as Error).message)}finally{setBusy(false)}}
 async function load(){setData(await read('/api/v1/campuses/'+campus+'/ledger/'))}
 useEffect(()=>{let active=true;setData(null);if(campus)read('/api/v1/campuses/'+campus+'/ledger/').then(d=>{if(active)setData(d)}).catch(()=>{});return()=>{active=false}},[campus]);
 if(!data)return null;
 async function dispatch(){setBusy(true);try{const r=await write('/api/v1/campuses/'+campus+'/ledger/','POST',{});setMessage(r.assigned.length+' Saver deliveries assigned.');await load()}catch(e){setMessage((e as Error).message)}finally{setBusy(false)}}
 return <OpsPanel title="Ledger & reconciliation" caption="Simulation only. Receivables need independent recovery; they do not reduce an existing settlement." actions={<>
  {['ledger','reconciliation'].map(k=><a className="document-link" key={k} href={'/api/v1/campuses/'+campus+'/finance/'+k+'.pdf'}>{k} report (PDF)</a>)}
 </>}>
  <div className="ops-grid">
   <div className="ops-stat"><span>Balance status</span><strong><OpsStatus state={data.balanced?'Balanced':'Review balance'}/></strong></div>
   <div className="ops-stat"><span>Immutable postings</span><strong>{data.postings}</strong></div>
   <div className="ops-stat"><span>Open items</span><strong>{data.discrepancy_count} discrepancies</strong></div>
  </div>
  <details><summary>Account balances (debit-positive)</summary>
   {Object.entries(data.balances).map(([account,n])=><div className="ops-row" key={account}><strong>{account}</strong><span>NGN {(n/100).toFixed(2)}</span></div>)}
   {Object.keys(data.balances).length===0&&<OpsEmpty>No account balances to display.</OpsEmpty>}
  </details>
  {(data.discrepancies.length>0||(data.reviews?.length??0)>0)&&<div className="ops-form-secondary">
   <h3>Discrepancy review</h3>
   {data.discrepancies.map((d,i)=><p role="alert" key={i}>{d.kind} · {d.reference}</p>)}
   {data.discrepancies.length>0&&<label>Discrepancy review note<input value={note} maxLength={300} onChange={e=>setNote(e.target.value)}/></label>}
   <div className="ops-actions">
    {data.discrepancies.map((d,i)=><button key={i} disabled={busy||!note.trim()} onClick={()=>action({action:'review',...d,note})}>Record review: {d.reference}</button>)}
    {data.discrepancies.some(d=>d.kind==='missing')&&<button disabled={busy} onClick={()=>action({action:'backfill'})}>Backfill missing source-backed postings</button>}
   </div>
   {data.reviews?.map((r,i)=><p key={i}>Reviewed {r.reference}: {r.note}</p>)}
  </div>}
  <details><summary>Scheduled work</summary>
   {data.scheduled_runs?.map((r,i)=><div className="ops-row" key={i}><div><strong>{r.kind} · {r.key}</strong><p>{r.last_error||'Attempts: '+r.attempts}</p></div><OpsStatus state={r.state}/></div>)}
   {!data.scheduled_runs?.length&&<OpsEmpty>No scheduled runs to display.</OpsEmpty>}
  </details>
  <div className="ops-actions">
   <button disabled={busy} onClick={dispatch}>Run Saver dispatch now</button>
   <a className="document-link" href="/delivery">Manual dispatch &amp; override</a>
   <a className="document-link" href="/refunds">Review refunds</a>
  </div>
  {message&&<OpsFeedback>{message}</OpsFeedback>}
 </OpsPanel>
}
