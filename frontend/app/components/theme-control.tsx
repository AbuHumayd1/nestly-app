'use client';
import {useEffect,useState} from 'react';
type Theme='system'|'light'|'dark';
export default function ThemeControl({settings=false}:{settings?:boolean}){
 const [theme,setTheme]=useState<Theme|null>(null);
 const [systemDark,setSystemDark]=useState(false);
 useEffect(()=>{const media=window.matchMedia('(prefers-color-scheme: dark)');const sync=()=>setSystemDark(media.matches);sync();media.addEventListener('change',sync);return()=>media.removeEventListener('change',sync)},[]);
 useEffect(()=>{
  let saved:Theme='system';
  try{const value=localStorage.getItem('nestly-theme');if(value==='light'||value==='dark')saved=value}catch{}
  setTheme(saved);
 },[]);
 useEffect(()=>{
  if(theme===null)return;
  const media=window.matchMedia('(prefers-color-scheme: dark)');
  const apply=()=>{const dark=theme==='dark'||theme==='system'&&media.matches;document.documentElement.dataset.theme=dark?'dark':'light';document.querySelector('meta[name="theme-color"]')?.setAttribute('content',dark?'#211B25':'#FAF6F0');const logo=document.querySelector<HTMLImageElement>('.nestly-header-logo');if(logo)logo.src=dark?'/brand/nestly-logo-dark.png':'/brand/nestly-logo.png';};
  apply();media.addEventListener('change',apply);return()=>media.removeEventListener('change',apply);
 },[theme]);
 useEffect(()=>{const sync=()=>{try{const value=localStorage.getItem('nestly-theme');setTheme(value==='light'||value==='dark'?value:'system')}catch{}};window.addEventListener('nestly-appearance',sync);window.addEventListener('storage',sync);return()=>{window.removeEventListener('nestly-appearance',sync);window.removeEventListener('storage',sync)}},[]);
 if(!settings)return null;
 const dark=theme==='dark'||(theme===null||theme==='system')&&systemDark;
 function choose(value:Theme){setTheme(value);try{if(value==='system')localStorage.removeItem('nestly-theme');else localStorage.setItem('nestly-theme',value)}catch{}window.dispatchEvent(new Event('nestly-appearance'))}
 return <div className="appearance-compact"><div style={{display:'flex',alignItems:'center',justifyContent:'space-between',gap:'12px'}}><span>Dark mode</span><button type="button" role="switch" aria-label="Dark mode" aria-checked={dark} disabled={theme===null} onClick={()=>choose(dark?'light':'dark')} style={{width:48,height:28,borderRadius:20,border:'1px solid currentColor',background:dark?'#9674b2':'#77717b',padding:3,display:'flex',alignItems:'center',justifyContent:dark?'flex-end':'flex-start',flexShrink:0}}><span aria-hidden="true" style={{width:20,height:20,borderRadius:'50%',background:'#fff'}}/></button></div><button type="button" onClick={()=>choose('system')} disabled={theme===null||theme==='system'} style={{background:'transparent',border:0,color:'inherit',textDecoration:theme==='system'?'none':'underline',padding:'12px 0',textAlign:'left'}}>{theme==='system'?'Following device appearance':'Follow device appearance'}</button></div>;
}
