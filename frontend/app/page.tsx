'use client';
import {useEffect} from 'react';
import {useRouter} from 'next/navigation';
import {useSession} from './lib/session-context';
import {useInstalled} from './lib/installed';
import FlagshipHome from './flagship-home';
export default function HomeEntry(){const state=useSession(),router=useRouter(),installed=useInstalled();useEffect(()=>{if(installed===true||(state.ready&&state.authenticated))router.replace('/home')},[state.ready,state.authenticated,installed,router]);if(!state.ready||installed===null||state.authenticated||installed===true)return <main className="store"><p role="status">Opening your corner of Nestly…</p></main>;return <FlagshipHome/>;}
