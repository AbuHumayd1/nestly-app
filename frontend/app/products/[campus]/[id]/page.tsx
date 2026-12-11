'use client';
import Link from 'next/link';
import {useParams,useSearchParams} from 'next/navigation';
import {useEffect,useState} from 'react';
import {CampusProvider,useCampus,catalogue,belongsToStorefront,storefrontProducts,money,storeLink,merchantLink,type Product,type Page} from '../../../lib/catalogue';
import {useCart} from '../../../lib/cart';
import {Icon,ProductPhoto} from '../../../components/shop-ui';
import {ProductTile} from '../../../components/commerce-catalogue';
import {CartSummary} from '../../../components/cart-checkout';
import '../../../hcd-commerce.css';
function Detail({id}:{id:number}){const {campus,selected,loading}=useCampus(),cart=useCart();const query=useSearchParams();const domain=query.get('domain')||'';const [product,setProduct]=useState<Product|null>(null),[related,setRelated]=useState<Product[]>([]),[busy,setBusy]=useState(true),[error,setError]=useState(''),[quantity,setQuantity]=useState(1),[attempt,setAttempt]=useState(0);
 useEffect(()=>{setProduct(null);setRelated([]);setError('');if(!campus){setBusy(false);return}const a=new AbortController();setBusy(true);if(!Number.isSafeInteger(id)||id<1){setError('This product is unavailable.');setBusy(false);return}catalogue<Product>('/api/v1/campuses/'+encodeURIComponent(campus)+'/products/'+id+'/'+(domain?'?domain='+encodeURIComponent(domain):''),a.signal).then(p=>{if(a.signal.aborted)return;if(!belongsToStorefront(p,domain))throw Error('This product is unavailable in this storefront.');setProduct(p);setQuantity(1);setBusy(false);return catalogue<Page<Product>>('/api/v1/campuses/'+encodeURIComponent(campus)+'/products/?'+new URLSearchParams({merchant:String(p.merchant),category:p.category,domain:p.category==='eats'?'eats':'care',page_size:'4'}),a.signal).then(d=>{if(!a.signal.aborted)setRelated(storefrontProducts(d.results,p.category==='eats'?'eats':'care').filter(x=>x.id!==p.id))}).catch(()=>{})}).catch(e=>{if(e.name!=='AbortError')setError(e.message)}).finally(()=>{if(!a.signal.aborted)setBusy(false)});return()=>a.abort()},[campus,id,domain,attempt]);
 const inCart=cart.campus===campus?(cart.lines.find(line=>line.product.id===id)?.quantity??0):0;
 const remaining=100-inCart;
 const addCount=Math.min(quantity,remaining);
 return <main className="commerce-detail hcd-market-detail" data-nestly-section={product?.category}><nav className="commerce-breadcrumb" aria-label="Breadcrumb"><Link href={storeLink(campus,product?.category)}><span aria-hidden="true" className="market-back-arrow">←</span> Catalogue</Link></nav>{loading||busy?<p className="commerce-detail-loading" role="status">Loading product…</p>:error||!product?<div className="commerce-empty"><Icon name="bag" size={36}/><h1>This product is unavailable.</h1><p>{error||'Choose an active campus from the catalogue to continue.'}</p>{campus&&<button className="shop-button shop-button-primary" onClick={()=>setAttempt(v=>v+1)}>Retry product</button>}<Link href="/store">Explore another campus</Link></div>:<><section className="commerce-product-detail"><ProductPhoto src={product.image} name={product.name} category={product.category}/><div className="hcd-product-buy">
 <Link className="commerce-detail-merchant" href={merchantLink(campus,product.merchant,product.category)}>{product.merchant_name}<Icon size={15}/></Link>
 <h1>{product.name}</h1>
 <strong className="commerce-detail-price">{money(product.price_kobo)}</strong>
 <span className={'commerce-availability '+(!product.available?'unavailable':'')}>{product.available?'Available in the campus catalogue':'Currently unavailable'}</span>
 <div className="commerce-detail-purchase purchase-rail">
  <div className="commerce-quantity" role="group" aria-label="Product quantity">
   <button type="button" disabled={!product.available||addCount<=1||cart.busy} aria-label="Decrease quantity" onClick={()=>setQuantity(addCount-1)}>−</button>
   <output aria-label="Quantity">{addCount}</output>
   <button type="button" disabled={!product.available||addCount>=remaining||cart.busy} aria-label="Increase quantity" onClick={()=>setQuantity(addCount+1)}>+</button>
  </div>
  <button type="button" className="shop-button shop-button-primary" disabled={!product.available||!selected||cart.busy||remaining<=0} onClick={()=>{if(selected&&addCount>0){cart.add(selected,product,addCount);setQuantity(1);}}}><span>Add to cart</span>{remaining>0&&<strong>{money(product.price_kobo*addCount)}</strong>}</button>
 </div>
 {product.description&&<p className="commerce-detail-description">{product.description}</p>}
 {remaining<=0&&<p className="purchase-limit">This cart already has the maximum of 100 for this item.</p>}
 <dl className="commerce-product-facts"><div><dt>Campus</dt><dd>{selected?.name}</dd></div><div><dt>Delivery</dt><dd>Options at checkout</dd></div></dl></div></section><CartSummary/>{related.length>0&&<section className="commerce-related"><div className="commerce-catalogue-heading"><h2>More from {product.merchant_name}</h2><Link href={merchantLink(campus,product.merchant,product.category)}>Visit storefront <Icon size={17}/></Link></div><div className="commerce-product-grid">{related.map(p=><ProductTile key={p.id} product={p}/>)}</div></section>}</>}</main>;
}
export default function ProductDetail(){const params=useParams<{campus:string;id:string}>();return <CampusProvider initialCampus={params.campus}><Detail id={Number(params.id)}/></CampusProvider>;}
