'use client';
import {useState} from 'react';
export default function ShareFamilyInvitation({id}:{id:number}){
 const [message,setMessage]=useState(''),[busy,setBusy]=useState(false);
 async function share(){setBusy(true);setMessage('');const url=new URL('/family?share='+id,location.origin).href;
  try{
   if(navigator.share){await navigator.share({title:'Nestly family invitation',text:'Open your private Nestly invitation. Sign in with the invited account to review and consent. Payments remain simulated.',url});setMessage('Sharing complete.')}
   else if(navigator.clipboard){await navigator.clipboard.writeText(url);setMessage('Invitation link copied. Only the invited account can consent.')}
   else setMessage(url);
  }catch(e){if((e as Error).name!=='AbortError')setMessage('Sharing unavailable. Try again or copy the link below. '+url)}finally{setBusy(false)}
 }
 return <div className="family-share-link"><button disabled={busy} onClick={()=>void share()}>Share invitation</button>{message&&<p role="status">{message}</p>}</div>;
}
