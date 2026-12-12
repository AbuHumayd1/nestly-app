'use client';
import Link from 'next/link';
import {usePathname} from 'next/navigation';
import {useEffect,useState,useRef} from 'react';
import {useSession} from './lib/session-context';
import {useInstalled} from './lib/installed';
import {useCart} from './lib/cart';
import {studentNavigation} from './lib/student-navigation';
import {Icon} from './components/shop-ui';
import './components/purchase-controls.css';

export default function AppShell({children}:{children:React.ReactNode}){
 const path=usePathname(),auth=useSession(),installed=useInstalled(),cart=useCart();
 const [open,setOpen]=useState(false);
 const toggle=useRef<HTMLButtonElement>(null);
 useEffect(()=>{setOpen(false)},[path]);
 useEffect(()=>{if(!open)return;const close=(e:KeyboardEvent)=>{if(e.key==='Escape'){setOpen(false);toggle.current?.focus()}};document.addEventListener('keydown',close);return()=>document.removeEventListener('keydown',close)},[open]);
 const home=auth.authenticated||installed?'/home':'/';
 const links=studentNavigation.map(link=>link.href==='/home'?{...link,href:home}:link);
 const active=(href:string)=>href==='/orders'?/^\/(orders|refunds)(\/|$)/.test(path):href==='/services'?/^\/(services|family|rewards)(\/|$)/.test(path):href==='/store'?/^\/(store|eats|products|shops)(\/|$)/.test(path):href==='/'?path==='/':path===href||path.startsWith(href+'/');
 const navLinks=links.map(({href,label})=><Link key={href} href={href} aria-current={active(href)?'page':undefined} onClick={()=>setOpen(false)}>{label}</Link>);
 const withBottom=Boolean(auth.authenticated||installed)&&path!=='/pay';
 const isPublicHome=path==='/'&&!withBottom;
 const desktopLinks=isPublicHome
  ? links.map(link=>({...link,label:link.href==='/eats'?'Nestly Eats':link.href==='/care'?'Nestly Care':link.label}))
  : links;
 return <><a className="nestly-skip" href="#nestly-content">Skip to content</a><header className={'nestly-header'+(withBottom?' nestly-app-header':isPublicHome?' nestly-public-home-header':'')}>
  <div className="nestly-header-inner">
   <Link href={home} aria-label="Nestly brand home"><img className="nestly-header-logo" src="/brand/nestly-logo.png" alt="Nestly"/></Link>
   <nav className="nestly-nav" aria-label="Main navigation">{desktopLinks.map(({href,label})=><Link key={href} href={href} aria-current={active(href)?'page':undefined}>{label}</Link>)}</nav>
   <div className="hcd-header-tools">
    <Link className="hcd-header-cart" href="/cart" aria-label={cart.count?'Shopping cart, '+cart.count+(cart.count===1?' item':' items'):'Shopping cart'} aria-current={path==='/cart'?'page':undefined}>
     <Icon name="bag" size={19}/><span className="hcd-cart-caption">Cart</span>{cart.count>0&&<span className="hcd-cart-count" aria-hidden="true">{cart.count>99?'99+':cart.count}</span>}
    </Link>
    <button ref={toggle} type="button" className="nestly-menu-toggle" aria-label={open?'Close navigation':'Open navigation'} aria-expanded={open} aria-controls="nestly-mobile-menu" onClick={()=>setOpen(v=>!v)}><svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">{open?<path d="M6 6l12 12M18 6L6 18"/>:<path d="M4 6h16M4 12h16M4 18h16"/>}</svg></button>
   </div>
  </div>
  <nav id="nestly-mobile-menu" className="nestly-mobile-menu" aria-label="Mobile navigation" hidden={!open}>
   <div className="hcd-menu-grid">{navLinks}</div>
   <Link href="/services" onClick={()=>setOpen(false)}>Gifts &amp; bundles</Link>
   <Link href="/family" onClick={()=>setOpen(false)}>Family & sponsorship</Link>
  </nav>
 </header><div key={path==='/pay'?'guest-payment':auth.revision} id="nestly-content" className={withBottom?'nestly-content-with-bottom':''} tabIndex={-1}>{children}</div>{withBottom&&<nav className="nestly-bottom-nav" aria-label="Student navigation">{links.map(({href,label,icon})=><Link key={href} href={href} aria-current={active(href)?'page':undefined}><span className="nestly-tab-icon" aria-hidden="true"><Icon name={icon} size={21}/></span><span>{label}</span></Link>)}</nav>}</>;
}
