import type {MetadataRoute} from 'next';
export default function manifest():MetadataRoute.Manifest{
 return {id:'/',name:'Nestly',short_name:'Nestly',description:'A little closer to home.',start_url:'/',scope:'/',display:'standalone',background_color:'#FAF6F0',theme_color:'#321B48',icons:[{src:'/icons/wordmark-192.png',sizes:'192x192',type:'image/png',purpose:'any'},{src:'/icons/wordmark-512.png',sizes:'512x512',type:'image/png',purpose:'any'},{src:'/icons/wordmark-maskable.png',sizes:'512x512',type:'image/png',purpose:'maskable'}]};
}
