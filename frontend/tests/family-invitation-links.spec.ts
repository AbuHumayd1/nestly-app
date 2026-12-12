import {test,expect} from '@playwright/test';
import {safeAccountNext} from '../app/lib/account-next';
const row={id:7,order:'11111111-1111-4111-8111-111111111111',customer:'student',sponsor:'family',state:'invited',amount_kobo:10000,payment_state:'pending',payment_reference:null};
test('account return destination retains only safe local paths and numeric family invitations',()=>{
 for(const value of ['/family?share=7','/cart','/eats','/care'])expect(safeAccountNext(value)).toBe(value);
 for(const value of ['https://evil.example','//evil.example','/family?share=7&next=https://evil.example','/family?share=-1','/family?share=0','/family?share=x','/family?share=7#private','/\\evil.example','/%2ffamily'])expect(safeAccountNext(value)).toBe('/home');
});
async function api(page:import('@playwright/test').Page,username:string|null,available=true){
 let state='invited';await page.route('**/api/v1/**',r=>{const req=r.request(),p=new URL(req.url()).pathname;
  if(p.endsWith('/session/'))return r.fulfill({json:{authenticated:username!==null,username,csrf:'synthetic'}});
  if(!username)return r.fulfill({status:403,json:{detail:'Sign in'}});
  if(p.endsWith('/sponsorships/7/')){if(!available)return r.fulfill({status:404,json:{detail:'Not found'}});if(req.method()==='POST')state=req.postDataJSON().action==='accept'?'accepted':'revoked';return r.fulfill({json:{...row,state}})}
  if(p.endsWith('/sponsorships/'))return r.fulfill({json:{results:available?[{...row,state}]:[]}});
  return r.fulfill({json:{results:[],next:null}});
 });
}
test('student copies a private invitation link without changing payment or consent',async({page})=>{
 await api(page,'student');await page.addInitScript(()=>{Object.defineProperty(navigator,'share',{value:undefined});Object.defineProperty(navigator,'clipboard',{value:{writeText:async(value:string)=>{(window as Window&{copied?:string}).copied=value}}})});
 const writes:string[]=[];page.on('request',r=>{if(r.method()!=='GET')writes.push(r.url())});
 await page.goto('/family');await page.getByRole('button',{name:'Share invitation',exact:true}).click();
 await expect(page.getByRole('status')).toContainText('Invitation link copied');expect(await page.evaluate(()=>(window as Window&{copied?:string}).copied)).toBe('http://127.0.0.1:3000/family?share=7');expect(writes).toEqual([]);
});
test('designated sponsor follows the link and deliberately consents; unrelated account sees no record',async({page})=>{
 await api(page,'family');await page.goto('/family?share=7');await expect(page.getByRole('article',{name:'Family invitation 7'})).toBeFocused();
 await expect(page.getByRole('button',{name:'Share invitation',exact:true})).toHaveCount(0);await page.getByRole('button',{name:'Sponsor: consent to this purchase'}).click();await expect(page.getByText(/student → family · accepted/)).toBeVisible();
 await page.unrouteAll({behavior:'wait'});await api(page,'unrelated',false);await page.reload();await expect(page.locator('main').getByRole('alert')).toContainText('unavailable to this account');await expect(page.getByRole('article',{name:'Family invitation 7'})).toHaveCount(0);
});
test('guest sign-in preserves the invitation selector without disclosing invitation details',async({page})=>{
 await api(page,null,false);await page.goto('/family?share=7');await expect(page.getByRole('link',{name:'Account sign in',exact:true})).toHaveAttribute('href','/account?next=%2Ffamily%3Fshare%3D7');await expect(page.getByRole('article',{name:'Family invitation 7'})).toHaveCount(0);
});
test('unavailable native sharing gives a copyable fallback, not an unhandled rejection',async({page})=>{
 await api(page,'student');await page.addInitScript(()=>{Object.defineProperty(navigator,'share',{value:async()=>{throw new Error('Unavailable')}})});
 await page.goto('/family');await page.getByRole('button',{name:'Share invitation',exact:true}).click();await expect(page.getByRole('status')).toContainText('/family?share=7');
});

test('an older invitation outside the first list page remains visible and refreshes after consent',async({page})=>{
 let state='invited';await page.route('**/api/v1/**',r=>{
  const p=new URL(r.request().url()).pathname;
  if(p.endsWith('/session/'))return r.fulfill({json:{authenticated:true,username:'family',csrf:'synthetic'}});
  if(p.endsWith('/sponsorships/7/')){if(r.request().method()==='POST')state='accepted';return r.fulfill({json:{...row,state}})}
  return r.fulfill({json:{results:[],next:null}});
 });
 await page.goto('/family?share=7');await expect(page.getByRole('article',{name:'Family invitation 7'})).toBeFocused();
 await page.getByRole('button',{name:'Sponsor: consent to this purchase'}).click();
 await expect(page.getByText(/student → family · accepted/)).toBeVisible();
 await expect(page.getByRole('button',{name:'Sponsor: consent to this purchase'})).toHaveCount(0);
});
