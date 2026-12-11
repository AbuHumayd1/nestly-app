'use client';
import Link from 'next/link';
import {useEffect,useState} from 'react';
import {useInstalled} from '../lib/installed';
import {roleWorkspaces} from '../lib/role-workspaces';
import {customerGreeting} from '../lib/customer-greeting';
import {useSession} from '../lib/session-context';
import {CampusProvider,useCampus,verticals,storeLink,money,catalogue,type Point} from '../lib/catalogue';
import {CampaignPhoto,Icon} from '../components/shop-ui';
import CampusSearch from '../components/campus-search';
import StudentMeals from '../components/student-meals';
import '../flagship.css';
import '../student.css';
type Order={id:string;state:string;campus:number;total_kobo:number};
function StudentHome(){const auth=useSession(),installed=useInstalled(),{campus}=useCampus();const [orders,setOrders]=useState<Order[]>([]),[ordersReady,setOrdersReady]=useState(false),[failed,setFailed]=useState(false),[attempt,setAttempt]=useState(0),[points,setPoints]=useState<Point[]>([]);
 useEffect(()=>{if(!auth.ready||!auth.authenticated){setOrders([]);setOrdersReady(false);return}const a=new AbortController();setOrdersReady(false);setFailed(false);catalogue<{results:Order[]}>('/api/v1/orders/?page_size=6',a.signal).then(d=>setOrders(d.results)).catch(e=>{if(e.name!=='AbortError')setFailed(true)}).finally(()=>{if(!a.signal.aborted)setOrdersReady(true)});return()=>a.abort()},[auth.ready,auth.authenticated,auth.username,attempt]);
 useEffect(()=>{setPoints([]);if(!campus)return;const a=new AbortController();catalogue<{enabled:boolean;results:Point[]}>('/api/v1/campuses/'+encodeURIComponent(campus)+'/collection-points/',a.signal).then(d=>{if(d.enabled)setPoints(d.results)}).catch(()=>{});return()=>a.abort()},[campus]);
 if(installed===null||(!auth.ready&&installed!==true))return <main className="store"><p role="status">Opening your Nestly home…</p></main>;
 if(!auth.authenticated&&installed!==true)return <main className="store"><h1>Sign in</h1><p>{auth.error||'Sign in to view your orders.'}</p><Link className="document-link" href="/account">Sign in</Link><Link className="document-link" href="/store">Explore your campus</Link>{auth.error&&<button onClick={()=>void auth.refresh()}>Try again</button>}</main>;
 const workspaces=roleWorkspaces(auth.roles);
 return <main className="student-home premium-student"><section className="student-welcome shop-section">
  <div className="hcd-home-search"><h1>{customerGreeting(auth.displayName)}</h1>{auth.authenticated&&workspaces.length>0&&<nav className="account-links nestly-home-workspaces" aria-label="Your workspaces">{workspaces.map(({href,label,icon})=><Link key={href} href={href}><Icon name={icon} size={20}/><span>{label}</span><Icon size={18}/></Link>)}</nav>}<CampusSearch student/>{points.length>0&&<span className="student-collection"><Icon name="pin" size={15}/>{points.length===1?points[0].name:points.length+' collection points available'} · choose at checkout</span>}</div>
 </section>
 <StudentMeals/>
 <section className="hcd-home-aisles shop-section"><div><h2>Shop by collection</h2></div><nav className="student-verticals" aria-label="Shopping collections">{verticals.filter(v=>v.key==='eats'||v.key==='care').map(v=><Link key={v.key} href={v.key==='eats'?(campus?'/eats?campus='+encodeURIComponent(campus):'/eats'):(campus?'/care?campus='+encodeURIComponent(campus):'/care')} data-nestly-section={v.key}><CampaignPhoto name={v.key}/><span><strong>Nestly {v.name}</strong></span></Link>)}</nav></section>
 {auth.authenticated&&<section className="student-orders shop-section"><div className="campus-live-heading"><h2>Your recent orders</h2><Link href="/orders">All orders <Icon size={17}/></Link></div>{!ordersReady?<p role="status">Checking your recent orders…</p>:failed?<div className="shop-state" role="alert"><p>Your orders couldn’t be loaded.</p><button onClick={()=>setAttempt(v=>v+1)}>Retry orders</button></div>:orders.length?<div className="student-order-list">{orders.map(o=><Link key={o.id} href={'/orders?order='+encodeURIComponent(o.id)}><Icon name="bag" size={24}/><div><strong>Order {o.id.slice(0,8)}</strong><span>{o.state.replaceAll('_',' ')}</span></div><strong>{money(o.total_kobo)}</strong><Icon size={18}/></Link>)}</div>:<div className="student-order-empty"><Icon name="bag" size={28}/><p>No orders yet.</p><Link href={storeLink(campus)}>Explore the catalogue <Icon size={17}/></Link></div>}</section>}
 <section className="student-story shop-section"><CampaignPhoto name="packs"/><div><h2>Gifts & care</h2><p>Send a thoughtful gift.</p><Link className="shop-button shop-button-primary" href="/services">Gifts & services <Icon/></Link><Link className="flagship-secondary" href="/rewards">Rewards & community <Icon size={17}/></Link><small>Gifting requires recipient consent. Payments remain simulated.</small></div></section></main>;
}
export default function Home(){return <CampusProvider><StudentHome/></CampusProvider>;}
