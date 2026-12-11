'use client';
import {createContext,useContext,useEffect,useState} from 'react';
const InstalledContext=createContext<boolean|null>(null);
export function InstalledProvider({children}:{children:React.ReactNode}){
 const [installed,setInstalled]=useState<boolean|null>(null);
 useEffect(()=>{
  const media=window.matchMedia('(display-mode: standalone)');
  const update=()=>setInstalled(media.matches||Boolean((navigator as Navigator&{standalone?:boolean}).standalone));
  update();media.addEventListener('change',update);
  return()=>media.removeEventListener('change',update);
 },[]);
 return <InstalledContext.Provider value={installed}>{children}</InstalledContext.Provider>;
}
export function useInstalled(){return useContext(InstalledContext)}
