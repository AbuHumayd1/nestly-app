'use client';
import {useEffect,useState} from 'react';
import AccountWorkspace,{useAccountIO} from '../components/account-workspace';
import {LifeEmpty,LifeHero,LifeLink,LifeSection,lifeState} from '../components/life-journey';
type Campus={slug:string;name:string};
type Rewards={code:string;points:number;entries:{id:number;kind:string;points:number}[];note:string};
type Ambassador={id:number;state:string;username:string;campus:string;can_review:boolean;verified_referrals:number;test_points:number};
export default function Rewards(){return <AccountWorkspace title="Rewards & community" path="/rewards" content={RewardsRecords}/>}
function RewardsRecords(){
 const {read,write}=useAccountIO();
 const [data,setData]=useState<Rewards|null>(null),[campuses,setCampuses]=useState<Campus[]>([]),[campus,setCampus]=useState(''),[code,setCode]=useState(''),[ambassadors,setAmbassadors]=useState<Ambassador[]>([]),[message,setMessage]=useState(''),[busy,setBusy]=useState(false);
 async function load(){setData(await read('/api/v1/rewards/'));setAmbassadors((await read('/api/v1/ambassadors/')).results)}
 useEffect(()=>{load().catch(()=>setMessage('Sign in to view rewards.'));read('/api/v1/campuses/').then(d=>{setCampuses(d.results);const saved=localStorage.getItem('nestly-delivery-campus');setCampus(d.results.some((c:Campus)=>c.slug===saved)?saved:d.results[0]?.slug||'')}).catch(()=>{})},[]);
 async function run(url:string,body:object){setBusy(true);try{await write(url,'POST',body);await load();setMessage('Saved. Signup alone earns no points.')}catch(e){setMessage((e as Error).message)}finally{setBusy(false)}}
 return <main className="store life-page">
  <LifeHero title="Rewards & community">{!data&&<LifeLink href="/account" primary>Account sign in</LifeLink>}</LifeHero>
  {message&&<p role="status" className="life-statusline">{message}</p>}
  <div className="life-grid">
   <div>
    <LifeSection id="referral" title="Referrals">
     {data?<div className="life-reward-balance">
      <h3>{data.points} test points</h3><p>{data.note}</p>
      <p>Your referral code: <code className="life-referral-code">{data.code}</code></p>
      <div className="life-actions"><button type="button" onClick={async()=>{try{await navigator.clipboard.writeText(data.code);setMessage('Referral code copied.')}catch{setMessage('Couldn’t copy automatically. Select and copy your referral code above.')}}}>Copy referral code</button><a className="document-link" href="/api/v1/rewards/report.pdf">Activity report (PDF)</a></div>
     </div>:<LifeEmpty title="Your rewards are private" copy="Sign in to see your points and referral code."/>}
     <div className="life-inline-fields">
      <label>Campus<select value={campus} onChange={e=>setCampus(e.target.value)}>{campuses.map(c=><option key={c.slug} value={c.slug}>{c.name}</option>)}</select></label>
      <label>Referred by (code)<input value={code} onChange={e=>setCode(e.target.value)}/></label>
     </div>
     <button className="life-main-action" disabled={busy||!code.trim()||!campus||!data} onClick={()=>run('/api/v1/rewards/',{campus,code})}>Save referral</button>
    </LifeSection>
    {data&&Boolean(data.entries.length)&&<LifeSection id="points-activity" title="Points activity">
     <ul className="life-list">{data.entries.map(e=><li key={e.id}><span>{lifeState(e.kind)}</span><strong>{e.points} points</strong></li>)}</ul>
    </LifeSection>}
   </div>
   <div>
    <LifeSection id="campus-ambassadors" title="Campus ambassadors" copy="Applications are reviewed. No automatic rewards or payments." aside={data?<a className="document-link" href="/api/v1/ambassadors/report.pdf">Ambassador report (PDF)</a>:null}>
     <button className="life-main-action" disabled={busy||!campus||!data} onClick={()=>run('/api/v1/ambassadors/',{campus,action:'apply'})}>Apply with my profile</button>
     {ambassadors.map(a=><article className="life-record" key={a.id}><h3>{a.username} · {a.state}</h3><p>{a.verified_referrals} qualifying referrals · {a.test_points} net test points</p>{a.can_review&&<div className="life-actions"><button disabled={busy} onClick={()=>run('/api/v1/ambassadors/',{campus:a.campus,id:a.id,action:'approve'})}>Approve ambassador</button><button disabled={busy} onClick={()=>run('/api/v1/ambassadors/',{campus:a.campus,id:a.id,action:'suspend'})}>Suspend ambassador</button></div>}</article>)}
    </LifeSection>
    <LifeSection id="nestly-pass" title="Nestly Pass" aside={<span className="life-status">In preparation</span>}><p>Enrolment, pricing, eligibility and benefits are not enabled.</p></LifeSection>
   </div>
  </div>
 </main>
}
