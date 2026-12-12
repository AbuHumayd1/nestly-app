'use client';
import {useEffect,useRef,useState} from 'react';
import {useSession} from '../lib/session-context';
import {read,session,write} from '../lib/session';
import {OpsWorkspace,OpsPanel,OpsStatus,OpsEmpty,OpsFeedback} from '../components/ops-workspace';
import {MerchantCentre,MerchantApplication} from './control-centre';

type Merchant={id:number;name:string;kind?:string};
type Item={id:number;name:string;description:string;category:string;price_kobo:number;stock:number;active:boolean;version:number;image:string|null};
const blank={name:'',description:'',category:'eats',price_kobo:0,stock:0,active:false};
export default function MerchantWorkspace(){
 const identity=useSession();
 const loadGeneration=useRef(0);
 const [editor,setEditor]=useState(false);const nameInput=useRef<HTMLInputElement>(null);
 const [auth,setAuth]=useState(false),[ready,setReady]=useState(false),[username,setUsername]=useState(''),[password,setPassword]=useState(''),[merchants,setMerchants]=useState<Merchant[]>([]),[merchant,setMerchant]=useState(0),[items,setItems]=useState<Item[]>([]),[editing,setEditing]=useState<Item|null>(null),[form,setForm]=useState(blank),[image,setImage]=useState<File|null>(null),[message,setMessage]=useState(''),[busy,setBusy]=useState(false),[page,setPage]=useState(1),[next,setNext]=useState(false);
 async function load(id:number,p=1){const generation=++loadGeneration.current;const d=await read('/api/v1/merchant/'+id+'/products/?page='+p);if(generation===loadGeneration.current){setItems(d.results);setNext(Boolean(d.next));}}
 useEffect(()=>{loadGeneration.current++;setItems([]);setMerchants([]);setMerchant(0);reset();setAuth(identity.authenticated)},[identity.username,identity.authenticated]);
 useEffect(()=>{session().then(d=>setAuth(d.authenticated)).catch(e=>setMessage(e.message)).finally(()=>setReady(true))},[]);
 useEffect(()=>{if(!auth)return;let active=true;read('/api/v1/merchant/').then(d=>{if(active){setMerchants(d.results);setMerchant(d.results[0]?.id||0)}}).catch(e=>{if(active)setMessage(e.message)});return()=>{active=false}},[auth,identity.username]);
 useEffect(()=>{if(merchant)load(merchant,page).catch(e=>setMessage(e.message));else setItems([])},[merchant,page]);
 useEffect(()=>{if(editor)nameInput.current?.focus()},[editor]);
 function reset(){setEditor(false);setEditing(null);setForm(blank);setImage(null);}
 function create(){reset();if(merchants.find(m=>m.id===merchant)?.kind==='care')setForm({...blank,category:'care'});setEditor(true);nameInput.current?.focus()}
 function edit(i:Item){setEditor(true);nameInput.current?.focus();setEditing(i);setForm({name:i.name,description:i.description,category:i.category,price_kobo:i.price_kobo,stock:i.stock,active:i.active});setImage(null);}
 async function save(){setBusy(true);setMessage('');try{const base='/api/v1/merchant/'+merchant+'/products/';let item=await write(editing?base+editing.id+'/':base,editing?'PATCH':'POST',editing?{...form,version:editing.version}:form);setEditing(item);if(image){const d=new FormData();d.append('image',image);d.append('version',String(item.version));item=await write(base+item.id+'/image/','POST',d);}reset();await load(merchant,page);setMessage('Product saved.')}catch(e){setMessage((e as Error).message);await load(merchant,page).catch(()=>{});}finally{setBusy(false)}}
 async function signIn(){setBusy(true);try{await write('/api/v1/session/','POST',{username,password});setAuth(true);setPassword('');setMessage('')}catch(e){setMessage((e as Error).message)}finally{setBusy(false)}}
 async function signOut(){try{await write('/api/v1/session/','DELETE');setAuth(false);setMerchant(0);setMerchants([]);reset();}catch(e){setMessage((e as Error).message)}}
 return <OpsWorkspace path="/merchant" title="Merchant workspace" description="Listings, stock and pricing." action={auth&&<button type="button" onClick={signOut}>Sign out</button>}>
  {!ready?<OpsFeedback>Loading your workspace…</OpsFeedback>:!auth?
   <OpsPanel title="Sign in to manage your shop" caption="Only approved merchants can change a shop catalogue.">
    <form onSubmit={e=>{e.preventDefault();void signIn()}}>
     <div className="ops-fields">
      <label>Username<input required autoComplete="username" value={username} onChange={e=>setUsername(e.target.value)}/></label>
      <label>Password<input required type="password" autoComplete="current-password" value={password} onChange={e=>setPassword(e.target.value)}/></label>
     </div>
     <button className="ops-primary" disabled={busy}>Sign in</button>
    </form>
   </OpsPanel>:
  <>
   <MerchantApplication key={identity.username||'anonymous'}/>
   {merchant>0&&<MerchantCentre key={String(identity.username)+merchant} id={merchant}/>}
   <OpsPanel title="Your shop" actions={<a className="document-link" href="/services">Bundles &amp; sourcing quotes</a>}>
    {merchants.length===1?<div className="ops-merchant-heading"><strong>{merchants[0].name}</strong></div>:merchants.length>1&&<div className="ops-controls">
     <label>Merchant<select value={merchant} onChange={e=>{setItems([]);setMerchant(Number(e.target.value));setPage(1);reset()}}>
      <option value={0}>Select merchant</option>{merchants.map(m=><option key={m.id} value={m.id}>{m.name}</option>)}
     </select></label>
    </div>}
    {merchants.length===0&&<OpsEmpty>No approved merchant assigned to your account.</OpsEmpty>}
   </OpsPanel>
   {merchant>0&&<div className={editor?'ops-columns':undefined}>
    <OpsPanel title="Product catalogue" actions={<button className="ops-primary" type="button" onClick={create}>Add product</button>}>
     {items.length===0?<OpsEmpty>No products on this page.</OpsEmpty>:<>
      <div className="ops-column-heading ops-merchant-row" aria-hidden="true"><span>Product</span><span>Price</span><span>Stock</span><span>Visibility</span><span/></div>
      <ul className="ops-list">{items.map(i=><li className="ops-row ops-merchant-row" key={i.id} data-current={editing?.id===i.id||undefined}>
       <div className="ops-product-id">{i.image&&<img src={i.image} alt="" width={42} height={42} loading="lazy"/>}<div><h3>{i.name}</h3><p className="ops-product-category">{i.category}</p></div></div>
       <span className="ops-data-number"><span className="ops-mobile-label">Price </span>₦{(i.price_kobo/100).toFixed(2)}</span>
       <span className="ops-data-number"><span className="ops-mobile-label">Stock </span>{i.stock}</span>
       <OpsStatus state={i.active?'Published':'Hidden'}/>
       <button onClick={()=>edit(i)} aria-label={'Edit '+i.name}>Edit</button>
      </li>)}</ul>
     </>}
     {(page>1||next)&&<div className="ops-pager"><button disabled={page===1} onClick={()=>setPage(page-1)}>Previous</button><span>Page {page}</span><button disabled={!next} onClick={()=>setPage(page+1)}>Next</button></div>}
    </OpsPanel>
    {editor&&<OpsPanel title={editing?'Edit product':'New product'} caption={editing?.name}>
     <form onSubmit={e=>{e.preventDefault();void save()}}>
      <div className="ops-fields">
       <label className="ops-wide">Product name<input id="ops-product-name" ref={nameInput} required maxLength={160} value={form.name} onChange={e=>setForm({...form,name:e.target.value})}/></label>
       <label className="ops-wide">Description<textarea maxLength={2000} value={form.description} onChange={e=>setForm({...form,description:e.target.value})}/></label>
       <label>Category<select value={form.category} onChange={e=>setForm({...form,category:e.target.value})}>{['eats','essentials','packs','care','academic'].filter(c=>{const kind=merchants.find(m=>m.id===merchant)?.kind;return kind==='eats'?c==='eats':kind==='care'?c!=='eats':true}).map(c=><option key={c}>{c}</option>)}</select></label>
       <label>Price (naira)<input required type="number" min="0.01" max="10000000" step="0.01" value={form.price_kobo/100} onChange={e=>setForm({...form,price_kobo:Math.round(Number(e.target.value)*100)})}/></label>
       <label>Stock<input required type="number" min="0" max="1000000" value={form.stock} onChange={e=>setForm({...form,stock:Number(e.target.value)})}/></label>
       <label className="ops-check"><input type="checkbox" checked={form.active} onChange={e=>setForm({...form,active:e.target.checked})}/> Published</label>
       <label className="ops-wide">Product photo<input key={editing?.id??'new'} type="file" accept="image/jpeg,image/png,image/webp" onChange={e=>setImage(e.target.files?.[0]||null)}/></label>
      </div>
      <div className="ops-actions"><button className="ops-primary" disabled={busy}>Save product</button><button type="button" onClick={reset}>Cancel</button></div>
     </form>
    </OpsPanel>}
   </div>}
  </>}
  {message&&<OpsFeedback>{message}</OpsFeedback>}
 </OpsWorkspace>
}
