'use client';
import Link from 'next/link';
import {useRouter} from 'next/navigation';
import {useState,type FormEvent} from 'react';
import {roleWorkspaces} from '../lib/role-workspaces';
import {customerGreeting} from '../lib/customer-greeting';
import {useSession} from '../lib/session-context';
import {write} from '../lib/session';
import ThemeControl from '../components/theme-control';
import {Icon,CampaignPhoto} from '../components/shop-ui';
import '../flagship.css';
import '../student.css';
import '../components/life-journey.css';
const nextPages=['/cart','/home','/orders','/store','/family','/services'];

function AppearanceSettings(){return <section className="appearance-panel" aria-labelledby="appearance-heading"><h2 id="appearance-heading">Appearance</h2><ThemeControl settings/></section>;}

export default function Account(){
 const state=useSession(),router=useRouter();
 const workspaces=roleWorkspaces(state.roles);
 const [showPassword,setShowPassword]=useState(false);
 const [username,setUsername]=useState(''),[password,setPassword]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('');
 async function signOut(){
  setBusy(true);setError('');
  try{await write('/api/v1/session/','DELETE');await state.refresh();router.replace('/account')}
  catch(e){setError((e as Error).message)}
  finally{setBusy(false)}
 }
 async function signIn(e:FormEvent<HTMLFormElement>){
  e.preventDefault();setBusy(true);setError('');
  try{
   await write('/api/v1/session/','POST',{username,password});
   setPassword('');await state.refresh();
   const next=new URLSearchParams(location.search).get('next')||'';
   router.replace(nextPages.includes(next)?next:'/home');
  }catch(e){setError((e as Error).message)}
  finally{setBusy(false)}
 }
 return <main className={state.authenticated?'student-account life-account nestly-my-account':'student-account life-account nestly-auth-entry'}>
  <section className="account-content" aria-labelledby="account-heading">
   
   <h1 id="account-heading" className="life-account-heading">{state.authenticated?'Account':'Sign in to Nestly'}</h1>
   {!state.ready?<p role="status">Checking your account…</p>:state.authenticated?<>
    <h2 className="account-user">{customerGreeting(state.displayName)}</h2>
    
    {workspaces.length>0&&<section className="nestly-workspace-group"><h3>Your workspace</h3><nav className="account-links" aria-label="Primary workspaces">{workspaces.map(({href,label,icon})=><Link key={href} href={href}><Icon name={icon} size={20}/><span>{label}</span><Icon size={18}/></Link>)}</nav></section>}
    {workspaces.length>0&&<h3 className="nestly-personal-heading">Personal</h3>}<nav className="account-links life-account-primary" aria-label="Quick account actions">
     <Link href="/orders"><Icon name="bag" size={19}/><span>Orders & receipts</span><Icon size={16}/></Link>
     <Link href="/home"><Icon name="home" size={19}/><span>Home & shopping</span><Icon size={16}/></Link>
    </nav>
    <nav className="account-links" aria-label="Account services">{[
     ['/family','Family & sponsorship','heart'],['/services','Gifts & bundles','gift'],['/refunds','Refunds','bag'],['/rewards','Rewards & community','user']
    ].map(([href,label,icon])=><Link key={href} href={href}><Icon name={icon} size={17}/><span>{label}</span><Icon size={16}/></Link>)}</nav>
    <AppearanceSettings/>
    <div className="life-account-footer"><small className="account-note">Preview only. Payments and payouts remain simulated.</small><button className="shop-button shop-button-dark life-account-signout" type="button" disabled={busy} onClick={signOut}>Sign out</button></div>
   </>:<>
    <p>Manage orders and pick up where you left off.</p>
    <form onSubmit={signIn}>
     <label>Username<input required autoComplete="username" maxLength={150} value={username} onChange={e=>setUsername(e.target.value)} disabled={busy}/></label>
     <div className="password-field"><label htmlFor="nestly-password">Password</label><div><input id="nestly-password" required autoComplete="current-password" type={showPassword?'text':'password'} value={password} onChange={e=>setPassword(e.target.value)} disabled={busy}/><button type="button" onClick={()=>setShowPassword(v=>!v)} aria-label={showPassword?'Hide password':'Show password'}>{showPassword?'Hide':'Show'}</button></div></div>
     <button className="shop-button shop-button-primary" disabled={busy}>{busy?'Signing in…':'Sign in'}<Icon/></button>
    </form>
    <Link className="life-link" href="/store">Continue as guest <Icon size={17}/></Link>
    <small className="account-note">Preview only. Payments and payouts remain simulated.</small>
   </>}
   {state.ready&&!state.authenticated&&<AppearanceSettings/>}
   {(error||state.error)&&<div className="shop-state" role="alert"><p>{error||state.error}</p>{state.error&&<button onClick={()=>void state.refresh()}>Check account again</button>}</div>}
  </section>
  <aside className="account-editorial" data-nestly-section="care" aria-label="About your Nestly account"><CampaignPhoto name="care" priority/></aside>
 </main>;
}
