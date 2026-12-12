'use client';
import {useEffect,useRef,useState} from 'react';
import {money} from '../lib/money';
import {useSession} from '../lib/session-context';
import '../components/guest-payments.css';
type Quote={amount_kobo:number;currency:string;expires_at:string;simulation_enabled:boolean};
type Receipt={amount_kobo:number;receipt:string;environment:string};
async function request(path:string,data:object){
 for(let attempt=0;attempt<2;attempt++){
  const bootstrap=await fetch('/api/v1/payment-links/session/',{cache:'no-store'});
  if(!bootstrap.ok)throw Error('Unavailable');
  const {csrf}=await bootstrap.json();
  const response=await fetch('/api/v1/payment-links/'+path+'/',{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json','X-CSRFToken':csrf},body:JSON.stringify(data)});
  // A concurrent session change can rotate the cookie. Refresh once; the
  // original immutable payment key/body is reused, never a second payment.
  if(response.status===403&&attempt===0)continue;
  if(!response.ok)throw Error(response.status===404?'unavailable':'retry');
  return response.json();
 }
 throw Error('retry');
}
export default function GuestPayment(){
 const {ready}=useSession();
 const token=useRef(''),key=useRef(''),heading=useRef<HTMLHeadingElement>(null);
 const [quote,setQuote]=useState<Quote|null>(null),[receipt,setReceipt]=useState<Receipt|null>(null),[consent,setConsent]=useState(false),[busy,setBusy]=useState(false),[loading,setLoading]=useState(true),[error,setError]=useState(''),[expired,setExpired]=useState(false);
 useEffect(()=>{
  if(!ready)return;
  // Fragments never reach HTTP logs. Keep capability/key only in this page's memory.
  const capability=location.hash.slice(1)||token.current;history.replaceState(history.state,'',location.pathname);
  if(!/^[A-Za-z0-9_-]{43}$/.test(capability)){setError('This payment link is unavailable. Ask the student for a new link.');setLoading(false);return}
  token.current=capability;if(!key.current)key.current=crypto.randomUUID();let active=true;
  request('resolve',{token:capability}).then(data=>{if(data.environment!=='simulation'||!Number.isSafeInteger(data.amount_kobo)||data.amount_kobo<=0||data.currency!=='NGN'||!Number.isFinite(Date.parse(data.expires_at))||typeof data.simulation_enabled!=='boolean')throw Error('unavailable');if(active)setQuote(data)}).catch(()=>{if(active)setError('This payment link is unavailable. Ask the student for a new link.')}).finally(()=>{if(active)setLoading(false)});
  return()=>{active=false};
 },[ready]);
 useEffect(()=>{if(!quote||receipt)return;const update=()=>setExpired(Date.now()>=Date.parse(quote.expires_at));update();const timer=setInterval(update,1000);return()=>clearInterval(timer)},[quote,receipt]);
 async function pay(){
  if(!consent||busy||expired)return;setBusy(true);setError('');
  try{const result=await request('simulate',{token:token.current,idempotency_key:key.current,consent:true});if(result.environment!=='simulation'||result.amount_kobo!==quote?.amount_kobo||typeof result.receipt!=='string'||!/^[a-f0-9-]{36}$/i.test(result.receipt))throw Error('retry');setReceipt(result);requestAnimationFrame(()=>heading.current?.focus())}
  catch(e){setError((e as Error).message==='unavailable'?'This payment link is unavailable. Ask the student for a new link.':'The result could not be confirmed. Retry to check the same simulated payment.')}
  finally{setBusy(false)}
 }
 return <main className="guest-payment-page"><section className="guest-payment-card" aria-labelledby="guest-payment-title">
  <p className="guest-payment-eyebrow">Family & care · simulation only</p>
  <h1 id="guest-payment-title" tabIndex={-1} ref={heading}>{receipt?'Simulated payment recorded':'Help with an order'}</h1>
  <p>No account is required. No real money is collected or transferred.</p>
  {loading&&<p role="status">Checking your link…</p>}
  {error&&<p role="alert">{error}</p>}
  {receipt?<div role="status"><p className="guest-payment-amount">{money(receipt.amount_kobo)}</p><p>Recorded once for this order. This is not proof of a bank transfer.</p><p>Simulation receipt: <span className="guest-payment-reference">{receipt.receipt}</span></p></div>:quote&&<>
   <p className="guest-payment-amount">{money(quote.amount_kobo)}</p>
   <p>The amount is fixed by the reserved order. The student’s name, items and delivery location are private.</p>
   <p>Link expires: <time dateTime={quote.expires_at}>{new Intl.DateTimeFormat('en-NG',{dateStyle:'medium',timeStyle:'short',timeZone:'Africa/Lagos'}).format(new Date(quote.expires_at))} WAT</time></p>
   {expired?<p role="status">This link has expired. Ask the student for a new link.</p>:!quote.simulation_enabled?<p role="status">Simulated payments are not enabled here. No funds can be taken.</p>:<form onSubmit={event=>{event.preventDefault();void pay()}}>
    <label className="guest-payment-consent"><input type="checkbox" checked={consent} disabled={busy} onChange={event=>setConsent(event.target.checked)}/><span>I consent to simulate paying for this order.</span></label>
    <button className="life-main-action" disabled={!consent||busy} aria-busy={busy}>{busy?'Recording…':'Simulate payment'}</button>
   </form>}
  </>}
 </section></main>;
}
