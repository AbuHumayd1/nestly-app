'use client';
import {createContext,useCallback,useContext,useEffect,useRef,useState} from 'react';
import {session} from './session';
type State={ready:boolean;authenticated:boolean;username:string|null;displayName:string|null;roles:string[];error:string;revision:number;refresh:()=>Promise<void>};
const Context=createContext<State|null>(null);
export function SessionProvider({children}:{children:React.ReactNode}){
 const [value,setValue]=useState({ready:false,authenticated:false,username:null as string|null,displayName:null as string|null,roles:[] as string[],error:'',revision:0});
 const generation=useRef(0);
 const refresh=useCallback(async()=>{const current=++generation.current;try{const d=await session();if(current===generation.current)setValue(old=>{const username=d.authenticated?d.username||null:null;const changed=old.ready&&(old.authenticated!==d.authenticated||old.username!==username);return {ready:true,authenticated:d.authenticated,username,displayName:d.authenticated&&typeof d.display_name==='string'?d.display_name.trim()||null:null,roles:d.authenticated&&Array.isArray(d.roles)?d.roles.filter(r=>typeof r==='string'):[],error:'',revision:old.revision+(changed?1:0)}})}catch{if(current===generation.current)setValue(old=>({ready:true,authenticated:false,username:null,displayName:null,roles:[],error:'We couldn’t check your account. Try again when you’re connected.',revision:old.revision+(old.authenticated?1:0)}))}},[]);
 useEffect(()=>{void refresh();const update=()=>void refresh();const storage=(e:StorageEvent)=>{if(e.key==='nestly-session-changed')update()};window.addEventListener('nestly-session-changed',update);window.addEventListener('focus',update);window.addEventListener('pageshow',update);window.addEventListener('storage',storage);return()=>{generation.current++;window.removeEventListener('nestly-session-changed',update);window.removeEventListener('focus',update);window.removeEventListener('pageshow',update);window.removeEventListener('storage',storage)}},[refresh]);
 return <Context.Provider value={{...value,refresh}}>{children}</Context.Provider>;
}
export function useSession(){const state=useContext(Context);if(!state)throw Error('Session provider missing');return state;}
