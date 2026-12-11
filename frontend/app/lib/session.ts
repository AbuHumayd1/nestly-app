export async function session(){const r=await fetch('/api/v1/session/',{cache:'no-store'});if(!r.ok)throw Error('Session unavailable');return r.json() as Promise<{authenticated:boolean;csrf:string;username?:string|null;display_name?:string|null;roles?:string[]}>;}
export async function write(path:string,method:string,data?:object|FormData,expectedUsername?:string){
 const identity=await session();if(expectedUsername!==undefined&&identity.username!==expectedUsername)throw Error('Your account changed. Reload before reserving.');const {csrf}=identity;
 const headers:Record<string,string>={'X-CSRFToken':csrf};
 if(data&&!(data instanceof FormData))headers['Content-Type']='application/json';
 const r=await fetch(path,{method,headers,body:data instanceof FormData?data:data?JSON.stringify(data):undefined});
 if(!r.ok){const result=await r.json().catch(()=>({}));throw Error(typeof result.detail==='string'?result.detail:JSON.stringify(result)||'Request failed');}
 if(path==='/api/v1/session/'&&typeof window!=='undefined'){window.dispatchEvent(new Event('nestly-session-changed'));try{localStorage.setItem('nestly-session-changed',String(Date.now()))}catch{}}
 return r.json();
}
export async function read(path:string){const r=await fetch(path,{cache:'no-store'});if(!r.ok)throw Error('Unable to load records');return r.json();}
