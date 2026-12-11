'use client';
import {useState} from 'react';
import {useRouter} from 'next/navigation';
import {storeLink,useCampus} from '../lib/catalogue';
import {Icon} from './shop-ui';

export default function CampusSearch({student=false}:{student?:boolean}){
 const {campuses,campus,selected,loading,error,more,select,retry,loadMore}=useCampus();
 const [query,setQuery]=useState('');
 const router=useRouter();
 return <div className={student?'campus-search-block campus-search-student':'campus-search-block'}>
  <form className="campus-searchbar" role="search" aria-label="Campus catalogue" action="/store" onSubmit={event=>{
   event.preventDefault();router.push(storeLink(campus,'',query.trim()));
  }}>
   <div className="campus-search-location"><Icon name="pin" size={18}/><label className="sr-only" htmlFor="campus-search-select">Campus</label><select id="campus-search-select" name="campus" title={selected?.name} value={campus} onChange={event=>select(event.target.value)} disabled={loading&&!campuses.length}>
    <option value="">{loading&&!campuses.length?'Finding campuses…':'Choose your campus'}</option>{campuses.map(c=><option key={c.id} value={c.slug}>{c.name}</option>)}
   </select></div>
   <div className="campus-search-query"><Icon name="search" size={18}/><label className="sr-only" htmlFor="campus-search-query">Search your campus</label><input id="campus-search-query" name="q" maxLength={100} value={query} onChange={event=>setQuery(event.target.value)} placeholder={student?"Meals, shops and essentials":"Search products"}/></div>
   <button type="submit" aria-label="Search catalogue"><Icon name="arrow" size={20}/></button>
  </form>
  {(error||more)&&<div className="campus-search-help">
   {error&&<p role="alert">{error} <button type="button" onClick={retry}>Try again</button></p>}
   {more&&<button type="button" onClick={loadMore} disabled={loading}>Load more campuses</button>}
  </div>}
 </div>;
}
