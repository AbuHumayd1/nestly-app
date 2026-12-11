import Link from 'next/link';
import type {ReactNode} from 'react';
import {CampaignPhoto,Icon} from './shop-ui';
import './life-journey.css';

export function LifeHero({title,copy,photo,children}:{title:string;copy?:string;photo?:'care'|'packs'|'hero';children?:ReactNode}) {
 return <header className={'life-hero'+(photo?' life-hero-photo':'')}>
  <div className="life-hero-copy">
   <h1>{title}</h1>
   {copy&&<p>{copy}</p>}
   {children&&<div className="life-actions">{children}</div>}
  </div>
  {photo&&<div className="life-photo" data-nestly-section={photo==='hero'?'eats':photo}><CampaignPhoto name={photo} priority/></div>}
 </header>;
}

export function LifeLink({href,children,primary=false}:{href:string;children:ReactNode;primary?:boolean}){
 return <Link className={'life-link'+(primary?' life-main-action':'')} href={href}>{children}<Icon size={16}/></Link>;
}

export function LifeSection({id,title,copy,aside,children}:{id:string;title:string;copy?:string;aside?:ReactNode;children:ReactNode}){
 return <section className="life-panel" aria-labelledby={id+'-title'} id={id}>
  <div className="life-panel-top"><div><h2 id={id+'-title'}>{title}</h2>{copy&&<p>{copy}</p>}</div>{aside}</div>
  {children}
 </section>;
}

export function LifeEmpty({title,copy,children}:{title:string;copy?:string;children?:ReactNode}){
 return <div className="life-empty"><div><strong>{title}</strong>{copy&&<p>{copy}</p>}{children}</div></div>;
}

export {money as lifeMoney} from '../lib/money';
export const lifeState=(state:string)=>state.replaceAll('_',' ').replaceAll('-',' ');
