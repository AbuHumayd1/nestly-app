import {test,expect} from '@playwright/test';
const campus={id:1,name:'Synthetic campus',slug:'test'};
const make=(category:string)=>({id:1,name:'Wrong-domain fixture',category,merchant:1,merchant_name:'Synthetic seller',price_kobo:10000,image:null,available:true,description:'',featured:false});
for(const [domain,wrong] of [['eats','care'],['care','eats']]){
 test(`${domain} rejects a contaminated list even if a server/proxy returns HTTP 200`,async({page})=>{
  await page.route('**/api/v1/**',r=>{const p=new URL(r.request().url()).pathname;return r.fulfill({json:p.endsWith('/session/')?{authenticated:false}:p.endsWith('/campuses/')?{results:[campus],next:null}:p.endsWith('/products/')?{results:[make(wrong)],count:1,next:null}:{results:[],next:null}})});
  await page.goto('/'+domain);await expect(page.getByText('Products unavailable. Please try again.',{exact:true})).toBeVisible();await expect(page.locator('.commerce-product')).toHaveCount(0);
 });
 test(`${domain} rejects a cross-domain detail payload before exposing purchase controls`,async({page})=>{
  await page.route('**/api/v1/**',r=>{const p=new URL(r.request().url()).pathname;return r.fulfill({json:p.endsWith('/session/')?{authenticated:false}:p.endsWith('/campuses/')?{results:[campus],next:null}:p.endsWith('/products/1/')?make(wrong):{results:[],next:null}})});
  await page.goto('/products/test/1?domain='+domain);await expect(page.getByRole('heading',{name:'This product is unavailable.',exact:true})).toBeVisible();await expect(page.getByRole('button',{name:/Add to cart/})).toHaveCount(0);
 });
}
test('non-food categories remain available together in Care',async({page})=>{
 await page.route('**/api/v1/**',r=>{const p=new URL(r.request().url()).pathname;return r.fulfill({json:p.endsWith('/session/')?{authenticated:false}:p.endsWith('/campuses/')?{results:[campus],next:null}:p.endsWith('/products/')?{results:['care','essentials','academic','packs'].map((c,i)=>({...make(c),id:i+1,name:c+' fixture'})),count:4,next:null}:{results:[],next:null}})});
 await page.goto('/care');await expect(page.locator('.commerce-product')).toHaveCount(4);
});
test('Home meals fail closed on non-food data without changing the approved hero',async({page})=>{
 await page.route('**/api/v1/**',r=>{const p=new URL(r.request().url()).pathname;return r.fulfill({json:p.endsWith('/session/')?{authenticated:true,username:'synthetic',display_name:'Student',csrf:'test'}:p.endsWith('/campuses/')?{results:[campus],next:null}:p.endsWith('/products/')?{results:[make('care')],count:1,next:null}:{results:[],next:null}})});
 await page.goto('/home');await expect(page.getByText('Meals couldn’t be loaded.',{exact:true})).toBeVisible();await expect(page.locator('.student-meal')).toHaveCount(0);
});
