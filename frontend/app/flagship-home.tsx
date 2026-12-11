'use client';
import Link from 'next/link';
import {CampusProvider,useCampus,verticals,storeLink,money} from './lib/catalogue';
import {CampaignPhoto,Icon,ProductPhoto,SectionHeading} from './components/shop-ui';
import {studentNavigation} from './lib/student-navigation';
import {useCampusMeals} from './components/student-meals';
import CampusSearch from './components/campus-search';
import CampusDiscovery from './components/campus-discovery';
import './flagship.css';

function PhonePreview(){const {campus,selected}=useCampus();const {data}=useCampusMeals(campus,2);return <div className="flagship-scene" aria-hidden="true"><img src="/brand/hero-left.svg" className="flagship-props flagship-props-left" alt="" width={584} height={705} fetchPriority="high"/><img src="/brand/hero-right.svg" className="flagship-props flagship-props-right" alt="" width={664} height={647} fetchPriority="high"/><div className="flagship-phone" aria-hidden="true"><div className="phone-screen premium-phone">
 <div className="phone-status"><span>9:41</span><span>● ▰</span></div><div className="phone-island"/>
 <div className="phone-brand"><img src="/brand/nestly-logo.png" alt="" width="240" height="73"/><span><Icon name="bag" size={17}/></span></div>
 <h2>Welcome to Nestly.</h2>
 <div className="phone-location"><Icon name="pin" size={12}/> <span>{selected?.name||'Choose your campus'}</span></div>
 <div className="phone-search"><Icon name="search" size={13}/> Meals, shops and essentials</div>
 <div className="phone-meal-title"><b>Meals near you</b><span>All meals →</span></div>
 {data?.items.length?<div className="phone-meal-grid">{data.items.map(p=><div key={p.id}><ProductPhoto src={p.image} name="" category={p.category}/><b>{p.name}</b><span>{money(p.price_kobo)}</span></div>)}</div>:<p className="phone-meal-empty">{campus?'Explore available meals':'Choose a campus to see what’s available.'}</p>}
 <div className="phone-bottom">{studentNavigation.map(({href,icon,label})=><span key={href}><Icon name={icon} size={13}/>{label}</span>)}</div>
 </div></div></div>;}
function Flagship(){const {campus}=useCampus();return <main className="flagship premium-flagship">
 <section className="flagship-hero shop-section">
  <div className="flagship-copy">
   <h1>A little closer to <span className="hero-home">home<svg viewBox="0 0 170 17" preserveAspectRatio="none" aria-hidden="true" focusable="false"><path d="M3 13C45 2 100 -1 164 8M130 7l34 1" fill="none" stroke="currentColor" strokeWidth="3.5" strokeLinecap="round"/></svg></span>.</h1>
   <p>Good food, thoughtful care and everyday essentials — all a little closer to you.</p>
   <CampusSearch/>
   <div className="flagship-actions"><Link className="shop-button shop-button-primary hcd-eats-cta" href={campus?'/eats?campus='+encodeURIComponent(campus):'/eats'}>Explore Nestly Eats <Icon/></Link></div>
  </div>
  <PhonePreview/>
 </section>
 {campus&&<CampusDiscovery key={campus}/>}
 <section className="shop-section flagship-collections" id="collections"><SectionHeading eyebrow="" title="Explore Nestly"/><div className="flagship-category-grid">{verticals.filter(v=>v.key==='eats'||v.key==='care').map(v=><Link key={v.key} data-nestly-section={v.key} className={'flagship-category collection-'+v.key} href={v.key==='care'?(campus?'/care?campus='+encodeURIComponent(campus):'/care'):storeLink(campus,v.key)}><CampaignPhoto name={v.key}/><div className="collection-copy"><h3>Nestly {v.name}</h3><span className="collection-action" aria-hidden="true"><Icon size={20}/></span></div></Link>)}</div></section>
 <section className="flagship-family shop-section"><div className="flagship-family-art"><CampaignPhoto name="packs"/></div><div className="flagship-family-copy"><h2>Gifts & family</h2><p>Send a gift or sponsor a student’s cart.</p><div className="flagship-actions"><Link className="shop-button shop-button-primary" href="/services">Send a gift <Icon/></Link><Link className="flagship-secondary" href="/family">Family purchases <Icon size={17}/></Link></div><small>Gifts require recipient consent. Payments remain simulated in this preview.</small></div></section>
 <section className="flagship-install shop-section"><div><h2>Get the Nestly app</h2><p>Install Nestly directly on your phone.</p><a className="flagship-secondary" href="#nestly-install">Add Nestly to your phone <Icon size={17}/></a></div><div className="install-monogram"><img src="/brand/nestly-symbol.png" alt="" width="170" height="170"/></div></section>
 <footer className="flagship-footer"><div className="flagship-footer-brand"><span aria-label="Nestly"><img src="/brand/nestly-logo.png" alt="" width="145" height="33"/></span><p>A little closer to home.</p><small>Preview only. No live payments or payouts.</small></div><nav aria-label="Nestly collections"><h2>Shop</h2>{verticals.filter(v=>v.key==='eats'||v.key==='care').map(v=><Link key={v.key} href={v.key==='care'?(campus?'/care?campus='+encodeURIComponent(campus):'/care'):storeLink(campus,v.key)}>Nestly {v.name}</Link>)}</nav><nav aria-label="Additional Nestly services"><h2>Services</h2>{[['/services','Services & gifting'],['/family','Family purchases'],['/orders','Your orders'],['/rewards','Rewards & community'],['/merchant','Merchant workspace'],['/delivery','Delivery workspace'],['/finance','Earnings & settlements']].map(([href,label])=><Link key={href} href={href}>{label}</Link>)}</nav><div className="flagship-footer-bottom"><span>Built around campus life.</span><a href="#nestly-content">Back to top ↑</a></div></footer>
 </main>;}
export default function FlagshipHome(){return <CampusProvider><Flagship/></CampusProvider>;}
