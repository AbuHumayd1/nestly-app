// Presentation only. Every workspace remains protected by server-side authorisation.
export function roleWorkspaces(roles:readonly string[]){
 const links:{href:string;label:string;icon:string}[]=[];
 if(roles.includes('merchant'))links.push({href:'/merchant',label:'Merchant workspace',icon:'store'});
 if(roles.includes('runner'))links.push({href:'/delivery',label:'Delivery workspace',icon:'truck'});
 if(roles.includes('executive'))links.push({href:'/executive',label:'Executive overview',icon:'ledger'});
 if(roles.includes('operations'))links.push({href:'/operations',label:'Campus operations',icon:'store'});
 if(roles.includes('operations'))links.push({href:'/delivery',label:'Campus delivery operations',icon:'truck'},{href:'/finance',label:'Finance & settlements',icon:'finance'},{href:'/reconciliation',label:'Reconciliation',icon:'ledger'});
 return links.filter((link,index)=>links.findIndex(other=>other.href===link.href)===index);
}
