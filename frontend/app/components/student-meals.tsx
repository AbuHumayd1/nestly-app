'use client';
import Link from 'next/link';
import {useEffect,useState} from 'react';
import {catalogue,storefrontProducts,money,productLink,useCampus,type Page,type Product} from '../lib/catalogue';
import {Icon,ProductPhoto} from './shop-ui';

export function useCampusMeals(campus:string,limit:number){
 const [result,setResult]=useState<{campus:string;items:Product[];error:boolean}|null>(null);
 const [retry,setRetry]=useState(0);
 useEffect(()=>{
  if(!campus)return;
  const request=new AbortController();
  catalogue<Page<Product>>('/api/v1/campuses/'+encodeURIComponent(campus)+'/products/?domain=eats&category=eats&page_size='+limit,request.signal)
   .then(({results})=>{if(!request.signal.aborted)setResult({campus,items:storefrontProducts(results,'eats'),error:false})})
   .catch(()=>{if(!request.signal.aborted)setResult({campus,items:[],error:true})});
  return ()=>request.abort();
 },[campus,limit,retry]);
 return {data:result?.campus===campus?result:null,reload:()=>{setResult(null);setRetry(n=>n+1)}};
}

export default function StudentMeals(){
 const {campus,selected,loading}=useCampus();
 const {data,reload}=useCampusMeals(campus,4);
 const eats=campus?'/eats?campus='+encodeURIComponent(campus):'/eats';
 return <section className="student-meals shop-section" aria-labelledby="student-meals-title">
  <div className="campus-live-heading"><h2 id="student-meals-title">Meals near you</h2><Link href={eats}>All meals <Icon size={16}/></Link></div>
  {loading&&!campus||campus&&!data?<p role="status">Finding campus meals…</p>:!campus?<p>Choose a campus to see what’s available.</p>:data?.error?<div role="alert"><p>Meals couldn’t be loaded.</p><button className="shop-text-button" onClick={reload}>Try again</button></div>:data?.items.length?<div className="student-meals-grid">
   {data.items.map(product=><Link className="student-meal" key={product.id} href={productLink(campus,product.id,'eats')}><ProductPhoto src={product.image} name={product.name} category={product.category}/><div><h3>{product.name}</h3><span>{product.merchant_name}</span><strong>{money(product.price_kobo)}</strong></div></Link>)}
  </div>:<p>No meals available{selected?' at '+selected.name:''} right now.</p>}
 </section>;
}
