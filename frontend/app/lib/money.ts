const ngn = new Intl.NumberFormat('en-NG',{style:'currency',currency:'NGN',minimumFractionDigits:0,maximumFractionDigits:2});
const ngnFractional = new Intl.NumberFormat('en-NG',{style:'currency',currency:'NGN',minimumFractionDigits:2,maximumFractionDigits:2});
export const money=(kobo:number)=>(kobo%100?ngnFractional:ngn).format(kobo/100);
