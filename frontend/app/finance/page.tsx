'use client';
import {useEffect,useState} from 'react';
import AccountWorkspace,{useAccountIO} from '../components/account-workspace';
import Ledger from './ledger';
import {OpsWorkspace,OpsSignIn,OpsPanel,OpsStatus,OpsEmpty,OpsFeedback} from '../components/ops-workspace';
type Campus={id:number;name:string;slug:string};
type Settlement={id:number;campus:number;beneficiary:number;kind:string;period_end:string;amount_kobo:number;state:string};
const earningsLabel:Record<string,string>={gross:'Gross earnings',merchant:'Merchant earnings',runner:'Runner earnings',platform:'Platform earnings'};
const money=(n:number)=>new Intl.NumberFormat('en-NG',{style:'currency',currency:'NGN'}).format(n/100);
export default function Finance(){return <AccountWorkspace title="Earnings & settlements" path="/finance" content={FinanceRecords} operational/>}
function FinanceRecords(){
 const {read,write}=useAccountIO();
 const [campuses,setCampuses]=useState<Campus[]>([]),[campus,setCampus]=useState(''),[rows,setRows]=useState<Settlement[]>([]),[totals,setTotals]=useState<Record<string,number>>({}),[message,setMessage]=useState(''),[busy,setBusy]=useState(false),[page,setPage]=useState(1),[next,setNext]=useState(false);
 async function load(p=page){const d=await read('/api/v1/settlements/?page='+p);setRows(d.results);setNext(Boolean(d.next))}
 async function run(fn:()=>Promise<void>){setBusy(true);setMessage('');try{await fn()}catch(e){setMessage((e as Error).message)}finally{setBusy(false)}}
 useEffect(()=>{read('/api/v1/campuses/').then(d=>{setCampuses(d.results);const saved=localStorage.getItem('nestly-delivery-campus');if(d.results.some((c:Campus)=>c.slug===saved))setCampus(saved!);else if(d.results.length===1)setCampus(d.results[0].slug)}).catch(()=>setMessage('Campus list unavailable.'));load(1).catch(()=>setMessage('Sign in to access settlements.'))},[]);
 useEffect(()=>{setTotals({});if(!campus)return;let active=true;read('/api/v1/campuses/'+campus+'/earnings/').then(d=>{if(active)setTotals(d)}).catch(()=>{});return()=>{active=false}},[campus]);
 const operations='gross'in totals;
 const visibleRows=rows.filter(r=>!campus||r.campus===campuses.find(c=>c.slug===campus)?.id);
 return <OpsWorkspace path="/finance" title="Earnings & settlements" description="Simulation only. No bank transfers." action={<OpsSignIn/>}>
  {message&&<OpsFeedback>{message}</OpsFeedback>}
  <OpsPanel title="Campus earnings">
   <div className="ops-controls"><label>Campus<select value={campus} onChange={e=>setCampus(e.target.value)}><option value="">Choose campus</option>{campuses.map(c=><option key={c.id} value={c.slug}>{c.name}</option>)}</select></label></div>
   <div className="ops-grid ops-summary">{Object.entries(totals).map(([k,v])=><div className="ops-stat" key={k}><span>{earningsLabel[k]??k.replaceAll('_',' ')}</span><strong>{money(v)}</strong></div>)}</div>
   {campus&&Object.keys(totals).length>0&&<div className="ops-actions ops-report-actions">
    <a className="document-link" href={"/api/v1/campuses/"+campus+"/earnings/report.pdf"}>Earnings report (PDF)</a>
    {operations&&<a className="document-link" href={"/api/v1/campuses/"+campus+"/reconciliation/report.pdf"}>Reconciliation (PDF)</a>}
   </div>}
  </OpsPanel>
  <OpsPanel title="Settlement history" actions={<>
   {operations&&<button className="ops-primary" disabled={busy} onClick={()=>run(async()=>{await write('/api/v1/campuses/'+campus+'/settlements/generate/','POST',{});await load(1);setPage(1);setMessage('Weekly draft settlements generated.')})}>Generate last week's settlements</button>}
   <button disabled={busy} onClick={()=>run(()=>load())}>Refresh</button>
   <a className="document-link" href="/api/v1/settlements/report.pdf">Download report (PDF)</a>
   <a className="document-link" href="/api/v1/settlements/export/">Raw CSV</a>
  </>}>
   {visibleRows.length===0&&<OpsEmpty>No settlements to display for this view.</OpsEmpty>}
   <ul className="ops-list">{visibleRows.map(r=><li className="ops-row" key={r.id}>
    <div><h3>{r.kind} · {money(r.amount_kobo)}</h3><p>Week ending {r.period_end}</p></div>
    <div className="ops-actions">
     <OpsStatus state={r.state}/>
     <a className="document-link" href={"/api/v1/settlements/"+r.id+"/statement.pdf"}>Statement (PDF)</a>
     {operations&&r.state==='draft'&&<button className="ops-primary" disabled={busy} onClick={()=>run(async()=>{await write('/api/v1/settlements/'+r.id+'/','POST',{action:'approve'});await load()})}>Approve simulation</button>}
     {operations&&r.state==='approved'&&<button className="ops-primary" disabled={busy} onClick={()=>run(async()=>{await write('/api/v1/settlements/'+r.id+'/','POST',{action:'simulate'});await load()})}>Simulate settlement</button>}
    </div>
   </li>)}</ul>
   {(page>1||next)&&<div className="ops-pager"><button disabled={busy||page===1} onClick={()=>run(async()=>{await load(page-1);setPage(page-1)})}>Previous</button><span>Page {page}</span><button disabled={busy||!next} onClick={()=>run(async()=>{await load(page+1);setPage(page+1)})}>Next</button></div>}
  </OpsPanel>
  <Ledger key={campus} campus={campus}/>
 </OpsWorkspace>
}
