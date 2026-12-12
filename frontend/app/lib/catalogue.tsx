'use client';
import {createContext,useContext,useEffect,useState,Suspense,type ReactNode} from 'react';
import {useSearchParams} from 'next/navigation';
export type Campus={id:number;name:string;slug:string};
export type Product={id:number;name:string;description:string;category:string;price_kobo:number;merchant:number;merchant_name:string;image:string|null;featured:boolean;available?:boolean};
export type Merchant={id:number;name:string;campus:number;featured:boolean;description?:string;kind?:string;preparation_minutes?:number;open_now?:boolean};
export type Tariff={mode:string;fee_kobo:number};
export type Point={id:number;name:string};
export type Page<T>={results:T[];next:string|null;count?:number};
// Validate returned data as well as query parameters. A stale proxy or malformed
// response must never put food on a non-food storefront (or the reverse).
export function belongsToStorefront(product:Pick<Product,'category'>,domain:string){
 const food=product.category==='eats';
 const nonFood=['care','essentials','academic','packs'].includes(product.category);
 // Unscoped Explore remains backward compatible with existing shared clients.
 return domain==='eats'?food:domain==='care'?nonFood:domain==='';
}
export function storefrontProducts(rows:Product[],domain:string){
 if(!Array.isArray(rows)||rows.some(p=>!p||!belongsToStorefront(p,domain)))throw Error('Catalogue response outside storefront');
 return rows;
}
export const verticals=[{key:'eats',name:'Eats',title:'Good food. Better days.',description:'Find your next campus comfort meal.'},{key:'care',name:'Care',title:'A little care goes a long way.',description:'Make room for your everyday wellbeing.'},{key:'packs',name:'Packs',title:'Thoughtfully put together.',description:'Little comforts, all in one place.'},{key:'essentials',name:'Essentials',title:'The everyday, sorted.',description:'Useful things for the life you’re building.'},{key:'academic',name:'Academic',title:'For your next big idea.',description:'Make a little space for brilliant work.'}] as const;
export {money} from './money';
export async function catalogue<T>(url:string,signal?:AbortSignal):Promise<T>{const r=await fetch(url,{signal,cache:'no-store'});if(!r.ok)throw Error(r.status===401?'Sign in to continue.':r.status===404?'This is no longer available at this campus.':'This is unavailable right now. Please try again.');return r.json();}
type CampusState={campuses:Campus[];campus:string;selected:Campus|undefined;loading:boolean;error:string;more:boolean;select:(slug:string)=>void;retry:()=>void;loadMore:()=>void};
const CampusContext=createContext<CampusState|null>(null);
function CampusState({children,initialCampus=''}:{children:ReactNode;initialCampus?:string}){
 const query=useSearchParams(),requested=initialCampus||query.get('campus')||'';
 const [campuses,setCampuses]=useState<Campus[]>([]),[campus,setCampus]=useState(''),[loading,setLoading]=useState(true),[error,setError]=useState(''),[page,setPage]=useState(1),[more,setMore]=useState(false),[attempt,setAttempt]=useState(0);
 useEffect(()=>setPage(1),[requested]);
 useEffect(()=>{const controller=new AbortController();setLoading(true);setError('');
  async function load(){const d=await catalogue<Page<Campus>>('/api/v1/campuses/'+(page>1?'?page='+page:''),controller.signal);let rows=d.results;
   if(page===1){let saved=requested;try{saved=saved||localStorage.getItem('nestly-delivery-campus')||''}catch{}
    let selected=rows.find(c=>c.slug===saved);
    if(saved&&!selected){try{selected=await catalogue<Campus>('/api/v1/campuses/'+encodeURIComponent(saved)+'/',controller.signal);rows=[...rows,selected]}catch(e){if((e as Error).name==='AbortError')throw e;}}
    if(controller.signal.aborted)return;const slug=selected?.slug||(!saved&&rows.length===1&&!d.next?rows[0].slug:'');setCampus(slug);if(slug)try{localStorage.setItem('nestly-delivery-campus',slug)}catch{}
   }
   if(controller.signal.aborted)return;setCampuses(old=>page===1?rows:[...old,...rows.filter(c=>!old.some(x=>x.slug===c.slug))]);setMore(Boolean(d.next));
  }
  load().catch(e=>{if(e.name!=='AbortError')setError('We couldn’t load campuses. Please try again.')}).finally(()=>{if(!controller.signal.aborted)setLoading(false)});return()=>controller.abort();
 },[page,attempt,requested]);
 function select(slug:string){if(slug&&!campuses.some(c=>c.slug===slug))return;setCampus(slug);try{localStorage.setItem('nestly-delivery-campus',slug)}catch{}}
 return <CampusContext.Provider value={{campuses,campus,selected:campuses.find(c=>c.slug===campus),loading,error,more,select,retry:()=>setAttempt(v=>v+1),loadMore:()=>setPage(p=>p+1)}}>{children}</CampusContext.Provider>;
}
export function CampusProvider({children,initialCampus=''}:{children:ReactNode;initialCampus?:string}){return <Suspense fallback={<p role="status">Opening your campus catalogue…</p>}><CampusState initialCampus={initialCampus}>{children}</CampusState></Suspense>;}
export function useCampus(){const value=useContext(CampusContext);if(!value)throw Error('Campus context is missing');return value;}
export function storeLink(campus:string,category='',q=''){const query=new URLSearchParams();if(campus)query.set('campus',campus);if(category)query.set('category',category);if(q)query.set('q',q);const route=category==='eats'?'/eats':verticals.some(v=>v.key===category)?'/care':'/store';return route+(query.size?'?'+query:'');}
export const productLink=(campus:string,id:number,domain='')=>'/products/'+encodeURIComponent(campus)+'/'+id+(domain?'?domain='+encodeURIComponent(domain):'');
export const merchantLink=(campus:string,id:number,category='',domain=category==='eats'?'eats':category?'care':'')=>{const query=new URLSearchParams();if(category)query.set('category',category);if(domain)query.set('domain',domain);return '/shops/'+encodeURIComponent(campus)+'/'+id+(query.size?'?'+query:'');};
