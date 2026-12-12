const destinations=['/cart','/home','/orders','/store','/eats','/care','/family','/services'];
export function safeAccountNext(value:string){
 if(destinations.includes(value))return value;
 // Only the numeric invitation selector is retained; it is not a bearer token.
 if(/^\/family\?share=[1-9]\d{0,17}$/.test(value))return value;
 return '/home';
}
