'use client';
import Link from 'next/link';
import {useSearchParams} from 'next/navigation';
import {useEffect,useState} from 'react';
import {CampusProvider,useCampus,catalogue,storefrontProducts,verticals,money,productLink,merchantLink,type Product,type Merchant,type Page} from '../lib/catalogue';
import {useSession} from '../lib/session-context';
import {useCart} from '../lib/cart';
import {write} from '../lib/session';
import CampusPicker from './campus-picker';
import CartCheckout,{CartSummary} from './cart-checkout';
import {CampaignPhoto,ProductPhoto,Icon} from './shop-ui';
import '../flagship.css';
import '../commerce.css';
import '../hcd-commerce.css';
export function ProductTile({product}:{product:Product}){
 const {selected,campus}=useCampus(),cart=useCart();
 const unavailable=product.available===false;
 return <article className="commerce-product" data-category={product.category}>
  <div className="market-photo-wrap">
   <Link className="commerce-product-image" href={productLink(campus,product.id,product.category==='eats'?'eats':'care')} aria-label={'View '+product.name}><ProductPhoto src={product.image} name={product.name} category={product.category}/></Link>
   {!unavailable&&<button type="button" className="market-quick-add" disabled={!selected||cart.busy} aria-label={'Add '+product.name+' to cart'} onClick={()=>selected&&cart.add(selected,product)}><span aria-hidden="true">+</span></button>}
  </div>
  <div className="hcd-product-info">
   <h3><Link href={productLink(campus,product.id,product.category==='eats'?'eats':'care')}>{product.name}</Link></h3>
   <div className="commerce-product-meta"><Link href={merchantLink(campus,product.merchant,product.category)}>{product.merchant_name}</Link></div>
   <div className="commerce-product-price"><strong>{money(product.price_kobo)}</strong>{unavailable&&<button type="button" className="market-tile-unavailable" disabled aria-label={'Add '+product.name+' to cart'}>Sold out</button>}</div>
   {product.featured&&<span className="hcd-product-badge"><Icon name="heart" size={13}/>Campus favourite</span>}
  </div>
 </article>;
}
export function CatalogueContent({initialCategory='',merchant,domain=''}:{initialCategory?:string;merchant?:Merchant;domain?:''|'eats'|'care'}){
 const basket=useCart(),query=useSearchParams(),auth=useSession();
 const choices=verticals.filter(v=>domain==='eats'?v.key==='eats':domain==='care'?v.key!=='eats':true);
 const [inlineCheckout,setInlineCheckout]=useState(false);
 useEffect(()=>{if(!basket.count&&!basket.reserved)setInlineCheckout(false)},[basket.count,basket.reserved]);
 const {campus,selected,loading:campusLoading}=useCampus(),[category,setCategory]=useState(initialCategory),[q,setQ]=useState(''),[favourites,setFavourites]=useState(false),[products,setProducts]=useState<Product[]>([]),[page,setPage]=useState(1),[next,setNext]=useState(false),[count,setCount]=useState<number|undefined>(),[loading,setLoading]=useState(false),[error,setError]=useState(''),[attempt,setAttempt]=useState(0),[merchants,setMerchants]=useState<Merchant[]>([]),[mPage,setMPage]=useState(1),[mNext,setMNext]=useState(false),[mLoading,setMLoading]=useState(false),[mError,setMError]=useState(''),[nomination,setNomination]=useState(''),[contact,setContact]=useState(''),[notice,setNotice]=useState(''),[nBusy,setNBusy]=useState(false);
 useEffect(()=>{const key=query.get('category');setCategory(domain==='eats'?'eats':initialCategory||(choices.some(v=>v.key===key)?key!:''));setQ((query.get('q')||'').slice(0,100));setPage(1)},[initialCategory,domain,query]);
 useEffect(()=>{setPage(1);setMPage(1);setNotice('')},[campus,category]);
 useEffect(()=>{setProducts([]);setCount(undefined);setError('');setNext(false);if(!campus){setLoading(false);return}const a=new AbortController();setLoading(true);const timer=setTimeout(()=>{const params=new URLSearchParams({domain,category,q,page:String(page),favourites:favourites?'1':'0'});if(merchant)params.set('merchant',String(merchant.id));catalogue<Page<Product>>('/api/v1/campuses/'+encodeURIComponent(campus)+'/products/?'+params,a.signal).then(d=>{if(a.signal.aborted)return;setProducts(storefrontProducts(d.results,domain));setCount(d.count);setNext(Boolean(d.next))}).catch(e=>{if(e.name!=='AbortError')setError('Products unavailable. Please try again.')}).finally(()=>{if(!a.signal.aborted)setLoading(false)})},250);return()=>{clearTimeout(timer);a.abort()}},[campus,domain,category,q,page,favourites,attempt,merchant?.id]);
 useEffect(()=>{setMerchants([]);setMError('');setMNext(false);if(!campus||merchant)return;const a=new AbortController();setMLoading(true);catalogue<Page<Merchant>>('/api/v1/campuses/'+encodeURIComponent(campus)+'/merchants/?'+new URLSearchParams({domain,category,page:String(mPage),page_size:'6'}),a.signal).then(d=>{if(!a.signal.aborted){setMerchants(d.results);setMNext(Boolean(d.next))}}).catch(e=>{if(e.name!=='AbortError')setMError('Campus sellers are unavailable right now.')}).finally(()=>{if(!a.signal.aborted)setMLoading(false)});return()=>a.abort()},[campus,domain,category,mPage,attempt,merchant?.id]);
 const vertical=verticals.find(v=>v.key===category),eats=domain==='eats'||category==='eats';
 const title=merchant?merchant.name:eats?'Nestly Eats':domain==='care'?'Nestly Care':'Explore';
 return <main className="commerce hcd-market" data-nestly-section={domain||vertical?.key}>
  <div className="commerce-body">
   <section id="catalogue" className="commerce-catalogue" aria-label="Campus catalogue">
    <div className="market-mast">
     <div><h1>{title}</h1>{merchant?.featured&&<span className="hcd-product-badge"><Icon name="heart" size={13}/>Campus favourite</span>}</div>
     {!domain&&!initialCategory&&!merchant&&<Link href={campus?'/eats?campus='+encodeURIComponent(campus):'/eats'} className="market-eats-link">Nestly Eats <Icon size={16}/></Link>}
    </div>
    {merchant?.description&&<p>{merchant.description}</p>}
    {merchant&&typeof merchant.open_now==='boolean'&&<p role="status">{merchant.open_now?'Accepting orders':'Closed for new orders'}{merchant.open_now&&merchant.preparation_minutes?` · Usually ready in ${merchant.preparation_minutes} minutes`:''}</p>}
    <div className="market-discovery">
     <CampusPicker locked={Boolean(merchant)}/>
     <label className="commerce-search"><Icon name="search" size={20}/><span className="sr-only">Search</span><input aria-label="Search" placeholder={eats?'Search meals or kitchens':domain==='care'?'Search Care products':'Search products'} maxLength={100} value={q} onChange={e=>{setQ(e.target.value);setPage(1)}}/>{q&&<button type="button" aria-label="Clear search" onClick={()=>{setQ('');setPage(1)}}>×</button>}</label>
    </div>
    <div className={eats?'market-filters market-meal-filters':'market-filters'}>
     {domain!=='eats'&&!initialCategory&&<nav className="commerce-choice-list" aria-label="Product categories">{[['','All'],...choices.map(v=>[v.key,v.name])].map(([key,label])=><button key={key} aria-pressed={category===key} onClick={()=>{setCategory(key);setPage(1)}}>{label}</button>)}</nav>}
     {eats&&<div className="commerce-cravings" aria-label="Food searches">{['All meals','Rice','Suya','Snacks','Drinks'].map((text,i)=><button key={text} aria-pressed={q===(i?text:'')} onClick={()=>{setQ(i?text:'');setPage(1)}}>{text}</button>)}</div>}
     {campus&&<button className="commerce-favourite" aria-pressed={favourites} onClick={()=>{setFavourites(!favourites);setPage(1)}}><Icon name="heart" size={16}/>Campus Favourites</button>}
    </div>
    <CartSummary/>
    {campus&&<div className="market-results-heading"><h2>{merchant?'Products':eats?'Meals':'Products'}</h2>{count!==undefined&&!loading&&<small>{count} {count===1?'item':'items'}</small>}</div>}
    <div aria-live="polite">{!campus?<div className="market-campus-empty"><div><h2>{campusLoading?'Finding your campus…':'Find what’s on your campus'}</h2><p>Select your campus to see what’s available.</p></div><CampaignPhoto name={vertical?.key||domain||'eats'} alt="" priority/></div>:loading?<div className="commerce-loading" role="status">Finding what’s available…<div aria-hidden="true"><span/><span/><span/></div></div>:error?<div className="shop-state" role="alert"><h3>Couldn’t load products</h3><p>{error}</p><button onClick={()=>setAttempt(v=>v+1)}>Retry products</button></div>:products.length?<div className="commerce-product-grid">{products.map(p=><ProductTile key={p.id} product={p}/>)}</div>:<div className="commerce-empty"><Icon name="search" size={32}/><h3>{q||favourites?'No matching products.':'No listings in this collection yet.'}</h3><p>{q||favourites?'Try another search or clear your filters.':'There are no available products in this campus collection yet.'}</p>{(q||favourites)&&<button className="commerce-text-button" onClick={()=>{setQ('');setFavourites(false);setPage(1)}}>Clear filters</button>}</div>}</div>{campus&&(page>1||next)&&<div className="commerce-pagination"><button disabled={page===1||loading} onClick={()=>setPage(p=>p-1)}>Previous</button><span>Page {page}</span><button disabled={!next||loading} onClick={()=>setPage(p=>p+1)}>Next</button></div>}</section>
 {!merchant&&campus&&<section className="commerce-sellers" id="campus-sellers"><div className="commerce-catalogue-heading"><div><h2>Campus sellers</h2></div></div>{mLoading?<p role="status">Finding approved sellers…</p>:mError?<div className="shop-state" role="alert"><p>{mError}</p><button onClick={()=>setAttempt(v=>v+1)}>Retry sellers</button></div>:merchants.length?<div className="commerce-seller-list">{merchants.map(m=><Link key={m.id} href={merchantLink(campus,m.id,category,domain||(category==='eats'?'eats':category?'care':''))}><span className="seller-initial" aria-hidden="true">{m.name.charAt(0)}</span><div><h3>{m.name}</h3><p>{m.featured?'Campus favourite':'Approved campus seller'}</p></div><Icon size={20}/></Link>)}</div>:<p className="commerce-note">No sellers in this collection yet.</p>}{(mPage>1||mNext)&&<div className="commerce-pagination"><button disabled={mPage===1||mLoading} onClick={()=>setMPage(p=>p-1)}>Previous sellers</button><button disabled={!mNext||mLoading} onClick={()=>setMPage(p=>p+1)}>Next sellers</button></div>}</section>}
 {(basket.count>0||basket.reserved)&&<details className="hcd-inline-checkout" open={inlineCheckout} onToggle={e=>setInlineCheckout(e.currentTarget.open)}><summary>Review checkout without leaving the catalogue</summary>{inlineCheckout&&<CartCheckout/>}</details>}
 {campus&&!merchant&&<details className="commerce-nomination"><summary>Nominate a campus favourite</summary><p>Nominate a seller for review.</p>{!auth.ready?<p role="status">Checking your account…</p>:!auth.authenticated?<Link className="shop-button shop-button-primary" href="/account?next=/store">Sign in to nominate <Icon/></Link>:<form onSubmit={async e=>{e.preventDefault();setNBusy(true);setNotice('');try{await write('/api/v1/campuses/'+encodeURIComponent(campus)+'/nominations/','POST',{name:nomination,contact});setNotice('Nomination submitted.');setNomination('');setContact('')}catch(e){setNotice((e as Error).message)}finally{setNBusy(false)}}}><label>Seller name<input required maxLength={160} value={nomination} onChange={e=>setNomination(e.target.value)} disabled={nBusy}/></label><label>Contact or location (optional)<input maxLength={200} value={contact} onChange={e=>setContact(e.target.value)} disabled={nBusy}/></label><button className="shop-button shop-button-primary" disabled={nBusy}>Nominate seller</button></form>}{notice&&<p role="status">{notice}</p>}</details>}
 {!eats&&!merchant&&<Link className="market-service-link" href="/services"><Icon name="gift" size={19}/> Gifts &amp; services <Icon size={17}/></Link>}</div></main>;
}
export default function CommerceCatalogue({initialCategory='',domain=''}:{initialCategory?:string;domain?:''|'eats'|'care'}){return <CampusProvider><CatalogueContent initialCategory={initialCategory} domain={domain}/></CampusProvider>;}
