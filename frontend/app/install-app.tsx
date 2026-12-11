'use client';
import {useEffect,useState} from 'react';
import {useInstalled} from './lib/installed';
import {usePathname} from 'next/navigation';
import {useSession} from './lib/session-context';
type InstallEvent=Event&{prompt:()=>Promise<void>;userChoice:Promise<{outcome:string}>};
export default function InstallApp(){
 const standalone=useInstalled(),path=usePathname(),{authenticated}=useSession();
 const [prompt,setPrompt]=useState<InstallEvent|null>(null),[ios,setIos]=useState(false),[help,setHelp]=useState(false),[installed,setInstalled]=useState(false);
 useEffect(()=>{
  setIos(/iPhone|iPad|iPod/.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1));
  const onPrompt=(e:Event)=>{e.preventDefault();setPrompt(e as InstallEvent)};
  const onInstalled=()=>{setInstalled(true);setPrompt(null)};
  window.addEventListener('beforeinstallprompt',onPrompt);window.addEventListener('appinstalled',onInstalled);
  if('serviceWorker'in navigator&&process.env.NODE_ENV==='production')navigator.serviceWorker.register('/sw.js',{scope:'/'}).catch(console.warn);
  return()=>{window.removeEventListener('beforeinstallprompt',onPrompt);window.removeEventListener('appinstalled',onInstalled)};
 },[]);
 async function install(){
  if(!prompt){setHelp(v=>!v);return;}
  setPrompt(null);
  try{
   await prompt.prompt();
   if((await prompt.userChoice).outcome==='accepted')setInstalled(true);
  }catch{setHelp(true);}
 }
 if(installed||standalone!==false||!(path==='/'||path==='/account'&&authenticated))return null;
 return <aside id="nestly-install" className="install-app"><button type="button" onClick={()=>void install()} aria-expanded={help}>Add Nestly to your phone</button>{help&&<p>{ios?'In Safari, tap Share, then Add to Home Screen.':'Open your browser menu and choose Install app or Add to Home Screen, if available.'}</p>}</aside>
}
