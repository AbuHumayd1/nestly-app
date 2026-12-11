'use client';
import {useEffect,useRef,useState} from 'react';
import {usePathname} from 'next/navigation';
import {useInstalled} from './lib/installed';
import {CampaignPhoto} from './components/shop-ui';
const key='nestly-onboarding-v1';
const slides=[
 {photo:'eats',title:'A little closer to home.',body:'Find meals and everyday essentials around campus.'},
 {photo:'care',title:'Make room for care.',body:'Shop personal care and everyday essentials.'},
 {photo:'packs',title:'Thoughtfulness travels.',body:'Send a gift or share a purchase with family.'},
] as const;
export default function InstalledLaunch(){
 const installed=useInstalled(),path=usePathname();
 const [done,setDone]=useState<boolean|null>(null),[step,setStep]=useState(0);
 const dialog=useRef<HTMLDialogElement>(null),title=useRef<HTMLHeadingElement>(null);
 useEffect(()=>{if(!installed)return;let value=false;try{value=localStorage.getItem(key)==='done'}catch{}setDone(value)},[installed]);
 const [launching,setLaunching]=useState(true);
 useEffect(()=>{
  const root=document.documentElement;
  const sync=()=>setLaunching(root.dataset.nestlyLaunching==='true');
  const observer=new MutationObserver(sync);
  observer.observe(root,{attributes:true,attributeFilter:['data-nestly-launching']});
  sync();return()=>observer.disconnect();
 },[]);
 const show=installed===true&&!launching&&done===false&&path==='/home';
 useEffect(()=>{const element=dialog.current;if(show&&element&&!element.open){element.showModal();title.current?.focus({preventScroll:true});}return()=>{if(element?.open)element.close()}},[show]);
 function finish(){try{localStorage.setItem(key,'done')}catch{}setDone(true)}
 const slide=slides[step];
 return <>
  <div className="nestly-launch-splash" data-nestly-splash role="status" aria-label="Opening Nestly">
   <div className="nestly-launch-brand"><img src="/brand/nestly-logo-dark.png" fetchPriority="high" alt="Nestly"/><span>A little closer to home.</span></div>
   <div className="nestly-launch-foot" aria-hidden="true"><i/><small>YOUR CAMPUS. YOUR EVERYDAY.</small></div>
  </div>
  {show&&<dialog ref={dialog} className="nestly-onboarding" aria-labelledby="nestly-onboarding-title" onCancel={e=>{e.preventDefault();finish()}}>
   <div className="nestly-onboarding-inner">
    <div className="nestly-onboarding-top">
     <img src="/brand/nestly-logo.png" alt="Nestly" width={118}/>
     <button type="button" className="nestly-onboarding-skip" onClick={finish}>Skip</button>
    </div>
    <div className="nestly-onboarding-photo"><CampaignPhoto name={slide.photo} priority/></div>
    <div className="nestly-onboarding-copy">
     <div className="nestly-onboarding-step" aria-label={`Step ${step+1} of ${slides.length}`} role="img">
      {slides.map((_,i)=><span key={i} data-current={i===step} />)}
     </div>
     <div aria-live="polite" aria-atomic="true">
      <h1 id="nestly-onboarding-title" ref={title} tabIndex={-1}>{slide.title}</h1>
      <p>{slide.body}</p>
     </div>
    </div>
    <div className="nestly-onboarding-actions">{step>0&&<button type="button" onClick={()=>setStep(v=>v-1)}>Back</button>}<button type="button" className="nestly-onboarding-next" onClick={()=>step===slides.length-1?finish():setStep(v=>v+1)}>{step===slides.length-1?'Explore Nestly':'Continue'}</button></div>
   </div>
  </dialog>}
 </>;
}
