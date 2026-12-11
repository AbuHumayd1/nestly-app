'use client';
import {useEffect,useState} from 'react';
import {read,write} from '../lib/session';
import {LifeEmpty,LifeHero,LifeLink,LifeSection,lifeMoney} from '../components/life-journey';
type Share={id:number;order:string;customer:string;sponsor:string;state:string;amount_kobo:number;payment_state:string;payment_reference:string|null};
export default function Family(){
 const [orders,setOrders]=useState<{id:string;state:string}[]>([]),[order,setOrder]=useState(''),[sponsor,setSponsor]=useState(''),[shares,setShares]=useState<Share[]>([]),[message,setMessage]=useState(''),[busy,setBusy]=useState(false),[username,setUsername]=useState(''),[authenticated,setAuthenticated]=useState<boolean|null>(null);
 async function load(){const d=await read('/api/v1/sponsorships/');setShares(d.results)}
 useEffect(()=>{read('/api/v1/session/').then(d=>{setUsername(d.username||'');setAuthenticated(Boolean(d.authenticated))}).catch(()=>setAuthenticated(false));load().catch(()=>setMessage('Sign in to manage family purchases.'));read('/api/v1/orders/').then(d=>{const pending=d.results.filter((o:{state:string})=>o.state==='pending');setOrders(pending);if(pending.length)setOrder(pending[0].id)}).catch(()=>{})},[]);
 async function run(fn:()=>Promise<void>){setBusy(true);try{await fn();await load();setMessage('Saved. Payments remain simulated.')}catch(e){setMessage((e as Error).message)}finally{setBusy(false)}}
 const allowInvite=orders.length>0;
 return <main className="store life-page">
  <LifeHero title="Family purchases" photo="packs" copy="Share an unpaid cart. You and your sponsor must both consent. Payments are simulated.">
   {authenticated===false&&<LifeLink href="/account?next=/family" primary>Account sign in</LifeLink>}
   <LifeLink href="/services">Gifts & requests</LifeLink>
  </LifeHero>
  {message&&<p role="status" className="life-statusline">{message}</p>}
  <div className="life-grid">
   <LifeSection id="family-invite" title="Invite a sponsor" >
    {allowInvite?<form onSubmit={e=>{e.preventDefault();void run(async()=>{await write('/api/v1/sponsorships/','POST',{order,sponsor})})}}>
     <div className="life-inline-fields">
      <label>Unpaid cart<select value={order} onChange={e=>setOrder(e.target.value)}>{orders.map(o=><option key={o.id} value={o.id}>{o.id.slice(0,8)}</option>)}</select></label>
      <label>Sponsor username<input autoComplete="off" value={sponsor} onChange={e=>setSponsor(e.target.value)}/></label>
     </div>
     <button className="life-main-action" disabled={busy||!sponsor.trim()}>Consent and invite sponsor</button>
    </form>:authenticated===null?<p role="status">Checking available carts…</p>:<LifeEmpty title={authenticated?'No unpaid carts':'Sign in to share a cart'} copy={authenticated?'Reserve an order first, then come back before it’s paid.':'Invitations and statements are private to the people involved.'}>
     <LifeLink href={authenticated?'/eats':'/account?next=/family'}>{authenticated?'Explore Nestly Eats':'Sign in'}</LifeLink>
    </LifeEmpty>}
   </LifeSection>
   <LifeSection id="family-activity" title="Activity" aside={authenticated||shares.length>0?<a className="document-link" href="/api/v1/sponsorships/statement.pdf">Sponsor statement (PDF)</a>:null}>
    {!shares.length?<LifeEmpty title="No invitations yet"/>:shares.map(s=><article className="life-record" key={s.id}>
     <div className="life-record-top"><h3>Cart {s.order.slice(0,8)}</h3><strong>{lifeMoney(s.amount_kobo)}</strong></div>
     <p>{s.customer} → {s.sponsor} · {s.state}</p>
     <p>Payment: {s.payment_state}</p>
     {s.payment_reference&&<small>Test payment reference: {s.payment_reference}</small>}
     {s.payment_state==='pending'&&s.state!=='revoked'&&<div className="life-actions">
      {username===s.sponsor&&s.state==='invited'&&<button className="life-main-action" disabled={busy} onClick={()=>run(async()=>{await write('/api/v1/sponsorships/'+s.id+'/','POST',{action:'accept'})})}>Sponsor: consent to this purchase</button>}
      <button disabled={busy} onClick={()=>run(async()=>{await write('/api/v1/sponsorships/'+s.id+'/','POST',{action:'revoke'})})}>Withdraw consent</button>
     </div>}
    </article>)}
   </LifeSection>
  </div>
 </main>
}
