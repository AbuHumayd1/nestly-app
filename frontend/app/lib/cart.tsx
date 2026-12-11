'use client';
import {createContext,useContext,useEffect,useRef,useState,type ReactNode} from 'react';
import {useSession} from './session-context';
import {write} from './session';
import type {Campus,Product} from './catalogue';
export type CartLine={product:Product;quantity:number};
export type DeliveryChoice={mode:string;point:number;fee:number;scheduled:string};
type Basket={campus:string;campusName:string;lines:CartLine[];key:string;delivery:DeliveryChoice;notice:string;reserved:{id:string;total_kobo:number;itemName?:string;otherItems:number}|null};
const blankDelivery=():DeliveryChoice=>({mode:'',point:0,fee:0,scheduled:''});
const blank=():Basket=>({campus:'',campusName:'',lines:[],key:'',delivery:blankDelivery(),notice:'',reserved:null});
type Cart=Basket&{busy:boolean;count:number;add:(campus:Campus,product:Product,quantity?:number)=>void;quantity:(id:number,count:number)=>void;clear:()=>void;updateDelivery:(choice:DeliveryChoice)=>void;reserve:()=>Promise<void>};
const Context=createContext<Cart|null>(null);
export function CartProvider({children}:{children:ReactNode}){
 const auth=useSession(),[basket,setBasket]=useState<Basket>(blank),[busy,setBusy]=useState(false),current=useRef(basket),locked=useRef(false),generation=useRef(0),identity=useRef<string|null|undefined>(undefined);
 current.current=basket;
 useEffect(()=>{if(!auth.ready)return;const next=auth.authenticated?auth.username||'authenticated':null;if(identity.current!==undefined&&identity.current!==next&&identity.current!==null){generation.current++;locked.current=false;setBusy(false);setBasket(blank())}identity.current=next},[auth.ready,auth.authenticated,auth.username]);
 function add(campus:Campus,product:Product,quantity=1){if(locked.current)return;setBasket(old=>{if(product.available===false)return {...old,notice:'This product is currently unavailable.'};if(old.lines.length&&(old.campus!==campus.slug||old.lines[0].product.merchant!==product.merchant))return {...old,notice:'Complete or clear your current merchant cart first. Your cart stays with its original campus and seller.'};if(!old.lines.some(l=>l.product.id===product.id)&&old.lines.length>=50)return {...old,notice:'Your cart can hold up to 50 different products.'};const count=Math.max(1,Math.min(100,Math.floor(quantity)));const lines=old.lines.some(l=>l.product.id===product.id)?old.lines.map(l=>l.product.id===product.id?{product,quantity:Math.min(100,l.quantity+count)}:l):[...old.lines,{product,quantity:count}];return {...old,campus:campus.slug,campusName:campus.name,lines,key:crypto.randomUUID(),notice:product.name+' added to your cart.',reserved:null,delivery:old.campus===campus.slug?old.delivery:blankDelivery()}})}
 function quantity(id:number,count:number){if(locked.current)return;setBasket(old=>({...old,lines:old.lines.flatMap(l=>l.product.id!==id?[l]:count<=0?[]:[{...l,quantity:Math.min(100,Math.floor(count))}]),key:crypto.randomUUID(),notice:'',reserved:null}))}
 function clear(){if(locked.current)return;setBasket(blank())}
 function updateDelivery(choice:DeliveryChoice){if(locked.current)return;setBasket(old=>JSON.stringify(old.delivery)===JSON.stringify(choice)?old:{...old,delivery:choice,key:crypto.randomUUID(),notice:'',reserved:null})}
 async function reserve(){if(locked.current||!current.current.lines.length)return;const snapshot=current.current,version=generation.current;locked.current=true;setBusy(true);try{const {mode,point,fee,scheduled}=snapshot.delivery;const order=await write('/api/v1/orders/','POST',{campus:snapshot.campus,idempotency_key:snapshot.key,lines:snapshot.lines.map(l=>({product:l.product.id,quantity:l.quantity})),...(mode?{delivery:{mode,point,expected_fee_kobo:fee,...(mode==='scheduled'?{scheduled_for:new Date(scheduled).toISOString()}:{})}}:{})},auth.username||undefined);if(version===generation.current)setBasket({...blank(),reserved:{id:order.id,total_kobo:order.total_kobo,itemName:order.lines?.[0]?.name,otherItems:Math.max(0,(order.lines?.length??0)-1)},notice:''})}catch(e){if(version===generation.current)setBasket(old=>({...old,notice:(e as Error).message}))}finally{if(version===generation.current){locked.current=false;setBusy(false)}}}
 return <Context.Provider value={{...basket,busy,count:basket.lines.reduce((n,l)=>n+l.quantity,0),add,quantity,clear,updateDelivery,reserve}}>{children}</Context.Provider>;
}
export function useCart(){const cart=useContext(Context);if(!cart)throw Error('Cart provider missing');return cart;}
