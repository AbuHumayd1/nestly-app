'use client';
import type {ReactNode} from 'react';
import Link from 'next/link';
import {useSession} from '../lib/session-context';
import './ops-workspace.css';

const modules = [
 { href:'/merchant', label:'Catalogue', icon:'catalogue' },
 { href:'/delivery', label:'Delivery', icon:'delivery' },
 { href:'/finance', label:'Earnings', icon:'earnings' },
 { href:'/reconciliation', label:'Reconcile', icon:'reconcile' },
 { href:'/refunds', label:'Refunds', icon:'refunds' },
];

function WorkspaceIcon({name}:{name:string}){
 const icons:Record<string,ReactNode>={
  catalogue:<><rect x="4" y="4" width="7" height="7" rx="1"/><rect x="13" y="4" width="7" height="7" rx="1"/><rect x="4" y="13" width="7" height="7" rx="1"/><rect x="13" y="13" width="7" height="7" rx="1"/></>,
  delivery:<><path d="M4 6h10v11H4zm10 4h3l3 3v4h-6"/><circle cx="8" cy="18" r="2"/><circle cx="17" cy="18" r="2"/></>,
  earnings:<><rect x="4" y="5" width="16" height="14" rx="2"/><path d="M4 9h16m-12 6h3"/></>,
  reconcile:<><path d="M6 4h9l3 3v13H6zM9 9h5m-5 4h6m-6 4h3"/></>,
  refunds:<><path d="M9 5 4 10l5 5m-5-5h10a5 5 0 1 1 0 10h-3"/></>,
 };
 return <svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{icons[name]}</svg>;
}

export function OpsWorkspace({path,title,description,action,children}:{path:string;title:string;description:string;action?:ReactNode;children:ReactNode}){
 const identity=useSession();
 return <main className="store ops-workspace">
  <nav className="ops-nav" aria-label="Workspace navigation">
   <span className="ops-nav-label" aria-hidden="true">Workspace</span>
   {identity.roles?.includes('executive')&&<Link href="/executive" aria-current={path==='/executive'?'page':undefined}>Executive overview</Link>}
   {identity.roles?.includes('operations')&&<Link href="/operations" aria-current={path==='/operations'?'page':undefined}>Campus operations</Link>}
   {modules.map(m=><Link key={m.href} href={m.href} aria-current={m.href===path?'page':undefined}><WorkspaceIcon name={m.icon}/><span>{m.label}</span></Link>)}
  </nav>
  <header className="ops-hero">
   <div><h1>{title}</h1>{description&&<p>{description}</p>}</div>
   {action&&<div className="ops-actions">{action}</div>}
  </header>
  <div className="ops-body">{children}</div>
 </main>;
}
export function OpsSignIn(){
 const {ready,authenticated}=useSession();
 return ready&&!authenticated?<Link className="document-link" href="/account">Account sign in</Link>:null;
}
export function OpsPanel({title,caption,actions,children}:{title:string;caption?:string;actions?:ReactNode;children:ReactNode}){
 return <section className="ops-panel"><header className="ops-panel-head"><div><h2>{title}</h2>{caption&&<p>{caption}</p>}</div>{actions&&<div className="ops-actions">{actions}</div>}</header>{children}</section>;
}
export function OpsStatus({state}:{state:string}){
 const tone=/^(active|delivered|paid|published|verified|simulated|balanced|online|approved)$/.test(state.toLowerCase())?'positive':/^(exception|failed|rejected|cancelled|review balance)$/.test(state.toLowerCase())?'attention':'neutral';
 return <span className="ops-state" data-tone={tone}>{state.replaceAll('_',' ')}</span>;
}
export function OpsEmpty({children}:{children:ReactNode}){return <p className="ops-empty">{children}</p>}
export function OpsFeedback({children,error=false}:{children:ReactNode;error?:boolean}){return <p role={error?'alert':'status'} className="ops-feedback">{children}</p>}
