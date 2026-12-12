'use client';
import {useEffect,useRef,useState} from 'react';
import {read,write} from '../lib/session';
import './guest-payments.css';
type Link={id:string;state:string;expires_at:string};
export default function GuestPaymentLinks({order,canCreate}:{order:string;canCreate:boolean}){
 const [links,setLinks]=useState<Link[]>([]),[url,setUrl]=useState(''),[message,setMessage]=useState(''),[busy,setBusy]=useState(false);
 const generation=useRef(0);
 useEffect(()=>{const current=++generation.current;setUrl('');setMessage('');setLinks([]);setBusy(false);read('/api/v1/orders/'+order+'/payment-links/').then(d=>{if(current===generation.current)setLinks(Array.isArray(d.results)?d.results:[])}).catch(()=>{});return()=>{generation.current++}},[order]);
 async function create(){const current=++generation.current;setBusy(true);setMessage('');try{const row=await write('/api/v1/orders/'+order+'/payment-links/','POST',{});if(current===generation.current){setLinks([row,...links.filter(l=>l.id!==row.id).map(l=>l.state==='active'?{...l,state:'revoked'}:l)]);setUrl(new URL('/pay#'+row.token,location.origin).href);setMessage('Only share this link with the intended payer. It expires within 15 minutes.')}}catch(e){if(current===generation.current)setMessage((e as Error).message)}finally{if(current===generation.current)setBusy(false)}}
 async function revoke(id:string){const current=++generation.current;setBusy(true);try{await write('/api/v1/payment-links/'+id+'/revoke/','POST',{});if(current===generation.current){setLinks(old=>old.map(l=>l.id===id?{...l,state:'revoked'}:l));setUrl('');setMessage('Link revoked. Any recorded payment is unchanged.')}}catch(e){if(current===generation.current)setMessage((e as Error).message)}finally{if(current===generation.current)setBusy(false)}}
 async function share(){try{if(navigator.share)await navigator.share({title:'Nestly family payment',text:'A private, expiring link for a simulated payment. No account required.',url});else if(navigator.clipboard){await navigator.clipboard.writeText(url);setMessage('Payment link copied.')}else setMessage('Copy the link below.')}catch(e){if((e as Error).name!=='AbortError')setMessage('Sharing unavailable. Copy the link below.')}}
 if(!canCreate&&!links.length)return null;
 return <section className="guest-payment-owner" aria-label="Family payment link"><h3>Family payment link</h3><p>Let someone help without creating an account. Payments are simulated. Anyone holding the link can use it until it expires or you revoke it.</p>
  {canCreate&&<button disabled={busy} onClick={()=>void create()}>Create simulated payment link</button>}
  {url&&<><label>Private payment link<input className="guest-payment-link-output" readOnly value={url} onFocus={e=>e.target.select()}/></label><button onClick={()=>void share()}>Share payment link</button></>}
  {message&&<p role="status">{message}</p>}
  {links.map(link=><div className="guest-payment-owner-record" key={link.id}><span>{link.state} · expires {new Date(link.expires_at).toLocaleTimeString('en-NG',{hour:'2-digit',minute:'2-digit',timeZone:'Africa/Lagos'})} WAT</span>{['active','paid'].includes(link.state)&&<button disabled={busy} onClick={()=>void revoke(link.id)}>Revoke payment link</button>}</div>)}
 </section>;
}
