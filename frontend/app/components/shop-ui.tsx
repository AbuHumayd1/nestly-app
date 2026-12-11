'use client';
import {useState} from 'react';
export function Icon({name='arrow',size=20}:{name?:string;size?:number}){const paths:Record<string,React.ReactNode>={food:<><path d="M4 3v7a3 3 0 0 0 6 0V3M7 3v18M18 3c-3 3-4 7-4 10h4v8M18 3v10"/></>,book:<><path d="M3 4h7l2 2 2-2h7v15h-7l-2 2-2-2H3Z M12 6v15"/></>,store:<><path d="M3 9h18l-2-6H5Z M5 9v12h14V9M9 21v-7h6v7"/></>,truck:<><path d="M3 5h12v12H3zM15 9h4l3 4v4h-7"/><circle cx="7" cy="19" r="2"/><circle cx="18" cy="19" r="2"/></>,finance:<><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M7 15h4"/></>,ledger:<><rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/></>,arrow:<path d="M4 12h15m-6-6 6 6-6 6"/>,pin:<><path d="M20 10c0 6-8 11-8 11S4 16 4 10a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/></>,search:<><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4.5 4.5"/></>,bag:<><path d="M5 7h14l1 14H4L5 7Z"/><path d="M8 8V6a4 4 0 0 1 8 0v2"/></>,home:<><path d="m3 10 9-7 9 7v11H3V10Z"/><path d="M9 21v-8h6v8"/></>,heart:<path d="M20 5c-3-3-6-1-8 1-2-2-5-4-8-1-4 4 2 10 8 15 6-5 12-11 8-15Z"/>,user:<><circle cx="12" cy="8" r="4"/><path d="M4 21v-2a8 8 0 0 1 16 0v2"/></>,gift:<><rect x="3" y="8" width="18" height="5" rx="1"/><path d="M5 13v8h14v-8M12 8v13"/><path d="M12 8C5 9 5 1 9 3c2 1 3 5 3 5Zm0 0c7 1 7-7 3-5-2 1-3 5-3 5Z"/></>};return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name]||paths.arrow}</svg>;}
export function CampaignPhoto({name,className='',priority=false,alt=''}:{name:string;className?:string;priority?:boolean;alt?:string}){const hero=name==='hero';return <img className={className} src={`/brand/campaign/${name}-${hero?1280:960}.webp`} srcSet={hero?`/brand/campaign/hero-800.svg 800w, /brand/campaign/hero-1280.svg 1280w`:`/brand/campaign/${name}-384.webp 384w, /brand/campaign/${name}-960.webp 960w`} sizes={hero?'(max-width: 760px) 100vw, 660px':'(max-width: 600px) 100vw, (max-width: 1000px) 50vw, 640px'} width={hero?1280:960} height={hero?1280:960} alt={alt} loading={priority?'eager':'lazy'} fetchPriority={priority?'high':'auto'}/>;}
const photoFraming:Record<string,string>={
 'fried-rice-goat-coleslaw.jpg':'lower-meal',
 'beef-suya.jpg':'lower-meal',
 'african-black-soap.jpg':'balanced-care',
 'shea-butter.jpg':'balanced-care',
 'cotton-buds.jpg':'balanced-care',
 'toothbrush.jpg':'lower-care',
 'notebook-and-pen.jpg':'balanced-care',
 'terry-towel.jpg':'balanced-care',
 'clothes-pegs.jpg':'balanced-care',
 'glass-container.jpg':'balanced-care',
};
// An editorial crop keyed to the photo, not to editable titles or product IDs.
// Tall and wide objects without a reviewed crop stay fully visible via contain.
function framingFor(src:string){
 const path=src.split(/[?#]/,1)[0];
 const match=path.match(/(?:^|\/)products\/nestly-phase8-demo-v1\/([a-z0-9-]+)-[a-f0-9]{20}\.jpg$/);
 const filename=match?.[1]+'.jpg';
 return match&&Object.hasOwn(photoFraming,filename)?photoFraming[filename]:undefined;
}
export function ProductPhoto({src,name,className='',category=''}:{src:string|null;name:string;className?:string;category?:string}){const [failedSrc,setFailedSrc]=useState<string|null>(null);return src&&failedSrc!==src?<img className={'shop-product-photo '+className} src={src} alt={name} data-photo-framing={framingFor(src)} width="500" height="400" loading="lazy" onError={()=>setFailedSrc(src)}/>:<div className={'shop-product-photo shop-photo-empty '+className}><Icon name={category==="eats"?"food":category==="care"?"heart":category==="packs"?"gift":category==="academic"?"book":"bag"} size={28}/><span>{src?'Photo unavailable':'No photo yet'}</span></div>;}
export function SectionHeading({eyebrow,title,children}:{eyebrow:string;title:string;children?:React.ReactNode}){return <div className="shop-section-heading"><div><span className="shop-eyebrow">{eyebrow}</span><h2>{title}</h2></div>{children}</div>;}
