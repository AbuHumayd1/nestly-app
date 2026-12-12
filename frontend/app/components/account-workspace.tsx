'use client';
import {useEffect,useMemo,useState,type ComponentType} from 'react';
import {useSession} from '../lib/session-context';
import {read,write} from '../lib/session';
import {LifeHero,LifeEmpty,LifeLink} from './life-journey';
import {OpsWorkspace,OpsPanel,OpsSignIn} from './ops-workspace';

// Key private component state by identity, including logout/login to the same account.
export default function AccountWorkspace({title,path,content:Content,operational=false}:{title:string;path:string;content:ComponentType;operational?:boolean}){
 const auth=useSession(),[next,setNext]=useState(path);
 useEffect(()=>{setNext(path+location.search)},[path]);
 if(auth.ready&&auth.authenticated&&auth.username)return <Content key={auth.username+':'+auth.revision}/>;
 const pending=!auth.ready;
 const message=auth.error||'Sign in to see your private records.';
 if(operational)return <OpsWorkspace path={path} title={title} description="Private account records" action={<OpsSignIn/>}><OpsPanel title={pending?'Checking your account…':'Private workspace'}>{pending?<p role="status">Checking your account…</p>:<><p>{message}</p>{auth.error&&<button onClick={()=>void auth.refresh()}>Try account check again</button>}</>}</OpsPanel></OpsWorkspace>;
 return <main className="store life-page"><LifeHero title={title}/>{pending?<p role="status">Checking your account…</p>:<LifeEmpty title="Your records are private" copy={message}>{auth.error&&<button onClick={()=>void auth.refresh()}>Try account check again</button>}<LifeLink href={'/account?next='+encodeURIComponent(next)}>{path==='/family'?'Account sign in':'Sign in'}</LifeLink></LifeEmpty>}</main>;
}

// Pin every mutation to the account that opened this component. A stale tab must
// never turn a prepared financial action into an action by the next account.
export function useAccountIO(){
 const auth=useSession();
 return useMemo(()=>({read,write:(path:string,method:string,data?:object|FormData)=>{
  if(!auth.authenticated||!auth.username)return Promise.reject(Error('Sign in before continuing.'));
  return write(path,method,data,auth.username);
 }}),[auth.authenticated,auth.username,auth.revision]);
}
