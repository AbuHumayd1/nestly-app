'use client';
import {useEffect,useState,useRef} from 'react';
import {read as readApi,write as writeApi} from '../lib/session';
import RunnerSummary from './runner-summary';
import {useSession} from '../lib/session-context';
import {OpsWorkspace,OpsSignIn,OpsPanel,OpsStatus,OpsEmpty,OpsFeedback} from '../components/ops-workspace';
type Campus={slug:string;name:string};
type Runner={id:number;username:string;verified:boolean;available:boolean};
type Delivery={id:number;order:string;point_name:string;mode?:string;batch?:number|null;runner:number|null;state:string;version:number;incident_open?:boolean;merchant_name?:string;items?:{name:string;quantity:number}[];history?:{action:string;state:string;created_at:string;note?:string}[]};
type Order={id:string;state:string;campus:number};
export default function DeliveryWorkspace(){
 const identity=useSession(),generation=useRef(0);
 const [incidentKey,setIncidentKey]=useState('');
 const [loadedScope,setLoadedScope]=useState('');
 const [group,setGroup]=useState<number[]>([]);
 const [campuses,setCampuses]=useState<(Campus&{id:number})[]>([]),[campus,setCampus]=useState(''),[mode,setMode]=useState('customer'),[deliveries,setDeliveries]=useState<Delivery[]>([]),[orders,setOrders]=useState<Order[]>([]),[points,setPoints]=useState<{id:number;name:string}[]>([]),[runners,setRunners]=useState<Runner[]>([]),[profile,setProfile]=useState<Runner|null>(null),[profileCampus,setProfileCampus]=useState(''),[order,setOrder]=useState(''),[point,setPoint]=useState(''),[runner,setRunner]=useState(''),[selected,setSelected]=useState<Delivery|null>(null),[note,setNote]=useState(''),[message,setMessage]=useState(''),[busy,setBusy]=useState(false),[page,setPage]=useState(1),[next,setNext]=useState(false);
 async function read(path:string){const request=generation.current;const data=await readApi(path);if(request!==generation.current)throw Error('Workspace changed.');return data}
 async function write(path:string,method:string,data?:object){const request=generation.current;const result=await writeApi(path,method,data,identity.username||undefined);if(request!==generation.current)throw Error('Workspace changed.');return result}
 async function run(fn:()=>Promise<void>){const request=generation.current;setBusy(true);setMessage('');try{await fn()}catch(e){if(request===generation.current)setMessage((e as Error).message)}finally{if(request===generation.current)setBusy(false)}}
 async function load(p=page){const d=await read('/api/v1/deliveries/?page='+p+(campus?'&campus='+encodeURIComponent(campus):''));setDeliveries(d.results);setNext(Boolean(d.next))}
 useEffect(()=>{readApi('/api/v1/campuses/').then(d=>{setCampuses(d.results);if(d.results.length===1)setCampus(d.results[0].slug)}).catch(()=>setMessage('Campus list unavailable.'))},[]);
 async function loadRole(){if(!campus||!campuses.some(c=>c.slug===campus))return;setPoints([]);setOrders([]);setRunners([]);setProfile(null);setProfileCampus('');setOrder('');setPoint('');setRunner('');if(mode==='customer'){const p=await read('/api/v1/campuses/'+campus+'/collection-points/');if(!p.enabled)throw Error('Internal delivery unavailable at this campus.');setPoints(p.results);const d=await read('/api/v1/orders/');setOrders(d.results.filter((o:Order)=>o.state==='paid'&&o.campus===campuses.find(c=>c.slug===campus)?.id));}else if(mode==='runner'){setProfile(await read('/api/v1/campuses/'+campus+'/runner/'));setProfileCampus(campus)}else if(mode==='operations'){setRunners((await read('/api/v1/campuses/'+campus+'/runners/')).results)}}
 useEffect(()=>{if(identity.ready&&identity.roles.length===1&&identity.roles[0]==='runner')setMode('runner')},[identity.ready,identity.username]);
 useEffect(()=>setIncidentKey(''),[selected?.id,identity.username]);
 const preferenceLoaded=useRef(false);
 useEffect(()=>{const saved=localStorage.getItem('nestly-delivery-campus');if(saved)setCampus(saved);preferenceLoaded.current=true},[]);
 useEffect(()=>{if(!campus||!preferenceLoaded.current||!campuses.some(c=>c.slug===campus))return;localStorage.setItem('nestly-delivery-campus',campus)},[campus,mode,campuses]);
 const scopeKey=JSON.stringify([identity.username,identity.revision,campus,mode]);
 useEffect(()=>{generation.current++;setLoadedScope('');setDeliveries([]);setOrders([]);setPoints([]);setRunners([]);setProfile(null);setProfileCampus('');setSelected(null);setGroup([]);setRunner('');setOrder('');setPoint('');setNote('');setMessage('');setBusy(false);setPage(1);setNext(false);if(identity.ready&&identity.authenticated){setLoadedScope(scopeKey);void run(async()=>{await load(1);await loadRole()})}return()=>{generation.current++}},[identity.ready,identity.authenticated,scopeKey,campuses]);
 useEffect(()=>{if(orders.length===1)setOrder(orders[0].id)},[orders]);
 useEffect(()=>{if(points.length===1)setPoint(String(points[0].id))},[points]);
 async function dispatchGroup(){const items=deliveries.filter(d=>group.includes(d.id)).map(d=>({id:d.id,version:d.version}));await write('/api/v1/delivery-batches/','POST',{runner:Number(runner),deliveries:items});setGroup([]);setSelected(null);await load();setMessage('Saver batch assigned.')}
 async function action(name:string){if(!selected)return;if(name==='incident'){const key=incidentKey||crypto.randomUUID();setIncidentKey(key);await write('/api/v1/experience/cases/','POST',{campus,delivery:selected.id,kind:'incident',body:note,key});setIncidentKey('');setMessage('Incident sent to campus operations. Collection is paused.')}else await write('/api/v1/deliveries/'+selected.id+'/','POST',{action:name,version:selected.version,...(name==='assign'?{runner:Number(runner)}:{}),note});setNote('');setSelected(await read('/api/v1/deliveries/'+selected.id+'/'));await load();}
 const actions:Record<string,Record<string,string[]>>={customer:{requested:[],picked_up:['confirm','report']},merchant:{requested:['prepare'],preparing:['ready']},runner:{assigned:['accept','reject','incident'],accepted:['pickup','incident'],picked_up:['report']},operations:{requested:['cancel'],ready:['assign'],assigned:['unassign'],picked_up:['report'],exception:['resolve']}};
 const selectedActions=selected?(actions[mode]?.[selected.state]||[]):[];
 const saver=deliveries.filter(d=>d.state==='ready'&&d.mode==='saver');
 const availableRunners=runners.filter(r=>r.verified&&r.available);
 return <OpsWorkspace path="/delivery" title="Delivery workspace" description="Track fulfilment and manage campus deliveries." action={<OpsSignIn/>}>
  {!identity.ready?<OpsFeedback>Checking your account…</OpsFeedback>:!identity.authenticated?<OpsEmpty>Sign in to access delivery records.</OpsEmpty>:loadedScope!==scopeKey?<OpsFeedback>Loading your workspace…</OpsFeedback>:<>
  <div className="ops-panel ops-delivery-settings">
   <div className="ops-delivery-scope">
   <div className="categories ops-toolbar" role="group" aria-label="Workspace">{['customer','merchant','runner','operations'].map(m=><button key={m} aria-pressed={mode===m} onClick={()=>{if(mode===m)return;setMode(m);setSelected(null);setPoints([]);setOrders([]);setProfile(null);setProfileCampus('');setRunners([]);setGroup([])}}>{m}</button>)}</div>
   <div className="ops-field"><label htmlFor="delivery-campus">Campus</label><select id="delivery-campus" value={campus} onChange={e=>{if(e.target.value===campus)return;setCampus(e.target.value);setPoints([]);setOrders([]);setProfile(null);setProfileCampus('');setRunners([]);setSelected(null);setGroup([])}}>
    <option value="">Choose campus</option>{campuses.map(c=><option key={c.slug} value={c.slug}>{c.name}</option>)}
   </select></div>
   </div>
  </div>
  {message&&<OpsFeedback>{message}</OpsFeedback>}
  <div className={selected?'ops-columns':''}>
   <OpsPanel title="Delivery queue" actions={<button disabled={busy} onClick={()=>run(()=>load())}>Refresh</button>}>
    {mode==='runner'&&campus&&profileCampus===campus&&<div className="ops-runner-strip" role="group" aria-label="Runner availability">
     <div><strong>Runner availability</strong><span><OpsStatus state={profile?.verified?'Verified':profile?'Verification required':'Not registered'}/>{profile&&<OpsStatus state={profile.available?'Online':'Offline'}/>}</span></div>
     {profile?.verified||profile?.available||!profile?<button className={profile&&!profile.available?'ops-primary':undefined} disabled={busy} onClick={()=>run(async()=>{setProfile(await write('/api/v1/campuses/'+campus+'/runner/','POST',{available:!!profile&&!profile.available}))})}>{!profile?'Register runner profile':profile.available?'Go offline':'Go online'}</button>:null}
    </div>}
    {deliveries.length===0&&<OpsEmpty>No delivery records to display.</OpsEmpty>}
    <ul className="ops-list">{deliveries.map(d=><li className="ops-row" key={d.id} data-current={selected?.id===d.id||undefined}>
     <div><h3>Order {d.order.slice(0,8)}</h3><p>{d.point_name}{d.batch?' · Saver batch '+d.batch:''}</p></div>
     <div className="ops-actions"><OpsStatus state={d.state}/><button disabled={busy} onClick={()=>run(async()=>{setSelected(await read('/api/v1/deliveries/'+d.id+'/'));setNote('')})}>View delivery {d.id}</button></div>
    </li>)}</ul>
    {(page>1||next)&&<div className="ops-pager"><button disabled={busy||page===1} onClick={()=>run(async()=>{await load(page-1);setPage(page-1)})}>Previous</button><span>Page {page}</span><button disabled={busy||!next} onClick={()=>run(async()=>{await load(page+1);setPage(page+1)})}>Next</button></div>}
   </OpsPanel>
   {selected&&<OpsPanel title={'Delivery '+selected.id} caption={selected.point_name} actions={<OpsStatus state={selected.state}/>}>
    {selected.merchant_name&&<p>Collect from {selected.merchant_name}</p>}
    {selected.items&&<ul>{selected.items.map((item,index)=><li key={index}>{item.quantity} × {item.name}</li>)}</ul>}
    {selected.incident_open&&<OpsFeedback>Collection is paused while campus operations reviews the incident.</OpsFeedback>}
    {mode==='customer'&&selected.state==='requested'&&<a className="document-link" href={'/refunds?order='+selected.order}>Request a refund</a>}
    {mode==='operations'&&selected.state==='ready'&&<><h3>Available runners</h3><div className="categories">{availableRunners.map(r=><button key={r.id} aria-pressed={runner===String(r.id)} onClick={()=>setRunner(String(r.id))}>{r.username}</button>)}</div></>}
    {selectedActions.some(a=>a==='report'||a==='resolve'||a==='incident')&&<details open={selected.state==='exception'||undefined}><summary>Delivery exception</summary><label>Exception note<textarea maxLength={300} value={note} onChange={e=>setNote(e.target.value)}/></label></details>}
    <div className="ops-actions">{selectedActions.map(a=><button className={['cancel','reject','unassign'].includes(a)?undefined:'ops-primary'} key={a} disabled={busy||(a==='assign'&&!runner)||(['report','resolve','incident'].includes(a)&&!note.trim())||(!!selected.incident_open&&['assign','accept','pickup','confirm','incident'].includes(a))} onClick={()=>run(()=>action(a))}>{a==='confirm'?'Confirm receipt':a==='pickup'?'Confirm collection':a==='incident'?'Report delivery issue':a==='reject'?'Decline assignment':a}</button>)}
     {selected.state==='delivered'&&<a className="document-link" href={'/api/v1/deliveries/'+selected.id+'/confirmation.pdf'}>Delivery confirmation (PDF)</a>}
    </div>
    <h3 className="ops-history-heading">Status history</h3>
    {selected.history?.length?<ol className="ops-timeline">{selected.history.map((h,i)=><li key={i}><strong>{h.action}</strong>{h.note&&<p>{h.note}</p>}<time dateTime={h.created_at}>{new Date(h.created_at).toLocaleString()}</time></li>)}</ol>:<OpsEmpty>No history recorded yet.</OpsEmpty>}
   </OpsPanel>}
  </div>
  {mode==='runner'&&campus&&<RunnerSummary key={scopeKey} campus={campus}/>}
  {mode==='customer'&&points.length>0&&<OpsPanel title="Request delivery">
   <div className="ops-field"><label htmlFor="paid-order">Paid order</label><select id="paid-order" value={order} onChange={e=>setOrder(e.target.value)}>
    <option value="">Choose order</option>{orders.map(o=><option key={o.id} value={o.id}>{o.id.slice(0,8)}</option>)}
   </select></div>
   <h3>Collection point</h3>
   <div className="categories">{points.map(p=><button key={p.id} aria-pressed={point===String(p.id)} onClick={()=>setPoint(String(p.id))}>{p.name}</button>)}</div>
   <button className="ops-primary" disabled={busy||!order||!point} onClick={()=>run(async()=>{await write('/api/v1/deliveries/','POST',{order,point:Number(point)});await load();setMessage('Delivery requested.')})}>Request delivery</button>
  </OpsPanel>}
  {mode==='operations'&&<>
   <OpsPanel title="Nestly Saver dispatch" caption="Select up to four ready Saver orders at the same collection point, then choose a runner.">
    {saver.length===0&&<OpsEmpty>No ready Saver orders to group on this page.</OpsEmpty>}
    <div className="categories">{saver.map(d=><button key={d.id} disabled={busy||(!group.includes(d.id)&&group.length>=4)} aria-pressed={group.includes(d.id)} onClick={()=>setGroup(old=>old.includes(d.id)?old.filter(id=>id!==d.id):[...old,d.id])}>Order {d.order.slice(0,8)} · {d.point_name}</button>)}</div>
    {group.length>=2&&<><div className="categories">{availableRunners.map(r=><button key={r.id} aria-pressed={runner===String(r.id)} onClick={()=>setRunner(String(r.id))}>{r.username}</button>)}</div><button className="ops-primary" disabled={busy||!runner} onClick={()=>run(dispatchGroup)}>Assign Saver batch</button></>}
   </OpsPanel>
   <OpsPanel title="Runner verification" caption="Only available, verified runners can be assigned.">
    {runners.length===0&&<OpsEmpty>No runners to display. Choose an assigned campus to see its runners.</OpsEmpty>}
    {runners.map(r=><article className="ops-row" key={r.id}><div><h3>{r.username}</h3><OpsStatus state={r.verified?'Verified':'Pending'}/></div><button disabled={busy} onClick={()=>run(async()=>{await write('/api/v1/runners/'+r.id+'/verify/','POST',{verified:!r.verified});await loadRole()})}>{r.verified?'Revoke verification':'Verify runner'}</button></article>)}
   </OpsPanel>
  </>}
 </>}
 </OpsWorkspace>
}
