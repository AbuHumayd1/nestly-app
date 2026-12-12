'use client';
import {useEffect,useRef,useState} from 'react';
import {read,write} from '../lib/session';
import {useSession} from '../lib/session-context';
import {LifeEmpty,LifeHero,LifeLink,LifeSection,lifeMoney,lifeState} from '../components/life-journey';
import {Icon} from '../components/shop-ui';
import OrderExperience from '../components/order-experience';
import GuestPaymentLinks from '../components/guest-payment-links';
import '../components/collection-journeys.css';
type Order={delivery_fee_kobo?:number;merchant_name?:string;item_name?:string|null;other_items?:number;created_at?:string;id:string;state:string;total_kobo:number;expires_at:string;payment_reference?:string;payment_state?:string;payment_mode?:string;lines?:{product_id:number;name:string;quantity:number;unit_kobo:number}[]};
const orderState=(state:string)=>state==='pending'?'Awaiting payment':lifeState(state);
const orderDate=(value:string|undefined)=>{
 if(!value)return '';
 const date=new Date(value);
 return Number.isNaN(date.getTime())?'':new Intl.DateTimeFormat('en-NG',{dateStyle:'medium',timeZone:'Africa/Lagos'}).format(date);
};
export default function Orders(){
 const auth=useSession(),guest=auth.ready&&!auth.authenticated&&!auth.error;
 const [orders,setOrders]=useState<Order[]>([]),[selected,setSelected]=useState<Order|null>(null),[message,setMessage]=useState(''),[loading,setLoading]=useState(true),[listFailed,setListFailed]=useState(false),[busy,setBusy]=useState('');
 const [page,setPage]=useState(1),[hasNext,setHasNext]=useState(false);
 const identity=useRef(0),listLatest=useRef(0),[owner,setOwner]=useState<string|null>(null);
 const latest=useRef(0),detail=useRef<HTMLDivElement>(null);
 const load=(target=1)=>{
  const version=identity.current,sequence=++listLatest.current;setLoading(true);
  return read('/api/v1/orders/'+(target>1?'?page='+target:'')).then(d=>{
   if(version!==identity.current||sequence!==listLatest.current)return;setOwner(auth.username);setOrders(Array.isArray(d)?d:d.results);setHasNext(!Array.isArray(d)&&Boolean(d.next));setPage(target);setListFailed(false);
  }).catch(()=>{if(version===identity.current&&sequence===listLatest.current){setOwner(auth.username);setListFailed(true);setMessage('Could not load orders. Please try again.')}}).finally(()=>{if(version===identity.current&&sequence===listLatest.current)setLoading(false)});
 };
 async function open(id:string,focus=false){
  const request=++latest.current;setBusy(id);setMessage('');
  try{const data=await read('/api/v1/orders/'+encodeURIComponent(id)+'/');if(request===latest.current){setSelected(data);if(focus)requestAnimationFrame(()=>detail.current?.focus());}}
  catch{if(request===latest.current){setSelected(null);setMessage('This order is unavailable to your account.');}}
  finally{if(request===latest.current)setBusy('')}
 }
 useEffect(()=>{const version=++identity.current;setOwner(null);setSelected(null);setOrders([]);setMessage('');setBusy('');const id=new URLSearchParams(location.search).get('order');
  if(!auth.ready||!auth.authenticated)return;
  void (async()=>{await load();if(version===identity.current&&id&&/^[a-f0-9-]{36}$/i.test(id))await open(id)})();
  return()=>{identity.current++;listLatest.current++;latest.current++}
 },[auth.ready,auth.authenticated,auth.username]);
 async function cancel(id:string){
  const request=++latest.current;setBusy(id);setMessage('');
  try{const data=await write('/api/v1/orders/'+encodeURIComponent(id)+'/','POST',{},auth.username||undefined);if(request===latest.current){setSelected(data);await load(page)}}
  catch(e){if(request===latest.current)setMessage((e as Error).message)}
  finally{if(request===latest.current)setBusy('')}
 }
 if(guest)return <main className="store life-page life-orders"><LifeHero title="Your orders"/><section className="commerce-empty nestly-guest-orders"><Icon name="bag" size={40}/><h2>Keep track of your orders</h2><p>Sign in to see your purchases and follow their progress.</p><LifeLink href="/account?next=/orders" primary>Sign in</LifeLink><LifeLink href="/eats">Continue browsing</LifeLink></section></main>;
 if(!auth.ready||!auth.authenticated)return <main className="store life-page"><LifeHero title="Your orders"/>{auth.error?<div role="alert"><p>{auth.error}</p><button onClick={()=>void auth.refresh()}>Try again</button></div>:<p role="status">Checking your account…</p>}</main>;
 if(owner!==auth.username)return <main className="store life-page"><LifeHero title="Your orders"/><p role="status">Loading your orders…</p></main>;
 return <main className="store life-page life-orders">
  <LifeHero title="Your orders"><LifeLink href="/refunds">Refunds</LifeLink></LifeHero>
  {message&&!guest&&<p role="status" className="life-statusline">{message}</p>}
  <div className="life-grid" data-detail={Boolean(selected&&!guest)}>
   <LifeSection id="recent-orders" title="History" aside={guest?<LifeLink href="/account?next=/orders">Account sign in</LifeLink>:null}>
    {guest?<LifeEmpty title="Orders are private to your account."/>:loading?<p role="status">Loading orders…</p>:listFailed?<button type="button" onClick={()=>{setMessage('');void load(page)}}>Retry orders</button>:!orders.length?<LifeEmpty title="No orders yet"><LifeLink href="/eats">Explore Nestly Eats</LifeLink></LifeEmpty>:<>
     <ol className="order-history-list">
      {orders.map(o=><li key={o.id}>
       <button type="button" className="order-history-entry" aria-label={'View order '+o.id.slice(0,8)+(o.item_name||o.merchant_name?', '+(o.item_name||o.merchant_name):'')} aria-controls="order-detail" aria-pressed={selected?.id===o.id} disabled={busy===o.id} onClick={()=>void open(o.id,true)}>
        <span className="order-history-icon" aria-hidden="true"><Icon name="bag" size={18}/></span>
        <span className="order-history-label"><strong>{o.item_name||o.merchant_name||('Order '+o.id.slice(0,8))}</strong>{o.item_name&&Boolean(o.other_items)&&<small>+ {o.other_items} more</small>}<span className="order-history-reference">{o.item_name&&o.merchant_name?<>{o.merchant_name} · </>:null}{(o.item_name||o.merchant_name)&&<>#{o.id.slice(0,8)}{orderDate(o.created_at)&&' · '}</>}{orderDate(o.created_at)&&<time dateTime={o.created_at}>{orderDate(o.created_at)}</time>}</span></span>
        <span className="order-history-amount"><strong>{lifeMoney(o.total_kobo)}</strong><span className="life-status" data-order-state={o.state}>{orderState(o.state)}</span></span>
        <Icon size={16}/>
       </button>
      </li>)}
     </ol>
     {(page>1||hasNext)&&<nav className="order-history-pages" aria-label="Order history pages"><button type="button" disabled={page===1} onClick={()=>void load(page-1)}>Previous</button><span>Page {page}</span><button type="button" disabled={!hasNext} onClick={()=>void load(page+1)}>Next</button></nav>}
    </>}
   </LifeSection>
   <div>
    <div id="order-detail" tabIndex={-1} ref={detail}>
     {selected&&!guest?<LifeSection id="selected-order" title="Order details" copy={(selected.lines?.[0]?.name?selected.lines[0].name+' · ':'')+'Order '+selected.id.slice(0,8)} aside={<span className="life-status" data-order-state={selected.state}>{orderState(selected.state)}</span>}>
      {Boolean(selected.lines?.length)&&<ul className="life-list">{selected.lines?.map(l=><li key={l.product_id}><span>{l.name} × {l.quantity}</span>{Number.isFinite(l.unit_kobo)&&<strong>{lifeMoney(l.unit_kobo*l.quantity)}</strong>}</li>)}</ul>}
      {typeof selected.delivery_fee_kobo==='number'&&<div className="order-delivery-fee"><span>Delivery fee</span><strong>{lifeMoney(selected.delivery_fee_kobo)}</strong></div>}
      <div className="life-order-total"><span>Order total</span><strong>{lifeMoney(selected.total_kobo)}</strong></div>
      <dl className="order-payment-facts">
       <div><dt>Payment</dt><dd>{selected.payment_mode==='test'?'Simulated':'Not live'}</dd></div>
       {selected.payment_reference&&<div><dt>Reference</dt><dd>{selected.payment_reference}</dd></div>}
      </dl>
      <div className="life-file-actions">
       <a className="document-link" href={'/api/v1/orders/'+selected.id+'/documents/summary.pdf'}>Order summary (PDF)</a>
       {selected.state==='pending'&&<a className="document-link" href={'/api/v1/orders/'+selected.id+'/documents/invoice.pdf'}>Invoice (PDF)</a>}
       {selected.state==='paid'&&selected.payment_state==='verified'&&<a className="document-link" href={'/api/v1/orders/'+selected.id+'/documents/receipt.pdf'}>Payment receipt (PDF)</a>}
      </div>
      {selected.state==='pending'&&<button type="button" disabled={busy===selected.id} onClick={()=>void cancel(selected.id)}>Cancel unpaid order</button>}
      <GuestPaymentLinks key={selected.id} order={selected.id} canCreate={selected.state==='pending'}/>
      <OrderExperience key={selected.id+auth.username} order={selected.id} state={selected.state}/>
      <div className="life-actions"><LifeLink href="/family">Invite a family sponsor</LifeLink><LifeLink href="/delivery">Delivery workspace</LifeLink></div>
     </LifeSection>:!guest?<LifeSection id="order-help" title="Order help">
      <div className="life-actions"><LifeLink href="/family">Invite a family sponsor</LifeLink><LifeLink href="/delivery">Delivery workspace</LifeLink></div>
     </LifeSection>:null}
    </div>
   </div>
  </div>
 </main>
}
