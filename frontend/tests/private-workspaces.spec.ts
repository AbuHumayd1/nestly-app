import {test,expect} from '@playwright/test';
test.use({serviceWorkers:'block'});
for(const path of ['/family','/rewards','/refunds','/finance','/reconciliation'])test(`guest ${path} makes no private record requests`,async({page})=>{
 let reads=0;await page.route('**/api/v1/**',r=>{if(new URL(r.request().url()).pathname.endsWith('/session/'))return r.fulfill({json:{authenticated:false,csrf:'test'}});reads++;return r.fulfill({json:{results:[]}})});await page.goto(path);await expect(page.getByText('Sign in to see your private records.')).toBeVisible();expect(reads).toBe(0);
});
test('family account switch clears private invitations and typed sponsor',async({page})=>{
 let username='first';const row={id:7,order:'11111111-1111-4111-8111-111111111111',customer:'first',sponsor:'family-private-person',state:'invited',amount_kobo:10000,payment_state:'pending',payment_reference:null};
 await page.route('**/api/v1/**',r=>{const path=new URL(r.request().url()).pathname;if(path.endsWith('/session/'))return r.fulfill({json:{authenticated:true,username,csrf:'test'}});if(path.endsWith('/sponsorships/'))return r.fulfill({json:{results:username==='first'?[row]:[]}});return r.fulfill({json:{results:[],next:null}})});
 await page.goto('/family');await expect(page.getByText('first → family-private-person · invited')).toBeVisible();username='second';await page.evaluate(()=>window.dispatchEvent(new Event('nestly-session-changed')));await expect(page.getByText('No invitations yet')).toBeVisible();await expect(page.getByText('first → family-private-person · invited')).toHaveCount(0);
});
test('stale financial consent action cannot run under a changed account',async({page})=>{
 let username='first',writes=0;
 await page.route('**/api/v1/**',r=>{const req=r.request(),path=new URL(req.url()).pathname;if(path.endsWith('/session/'))return r.fulfill({json:{authenticated:true,username,csrf:'test'}});if(req.method()!=='GET')writes++;if(path.endsWith('/sponsorships/'))return r.fulfill({json:{results:[{id:7,order:'11111111-1111-4111-8111-111111111111',customer:'first',sponsor:'sponsor',state:'invited',amount_kobo:10000,payment_state:'pending',payment_reference:null}]}});return r.fulfill({json:{results:[],next:null}})});
 await page.goto('/family');await expect(page.getByRole('button',{name:'Withdraw consent'})).toBeVisible();username='second';await page.getByRole('button',{name:'Withdraw consent'}).click();await expect(page.getByRole('status')).toContainText('Your account changed');expect(writes).toBe(0);
});
test('late rewards response from the previous account stays invisible',async({page})=>{
 let username='first';let release:(()=>void)|undefined;const held=new Promise<void>(r=>{release=r});let firstStarted=false;
 await page.route('**/api/v1/**',async r=>{const path=new URL(r.request().url()).pathname;if(path.endsWith('/session/'))return r.fulfill({json:{authenticated:true,username,csrf:'test'}});if(path.endsWith('/rewards/')){const old=username==='first';if(old){firstStarted=true;await held}return r.fulfill({json:{code:old?'PRIVATE-OLD-CODE':'SECOND-CODE',points:0,entries:[],note:'Test points only'}})}return r.fulfill({json:{results:[],next:null}})});
 await page.goto('/rewards');await expect.poll(()=>firstStarted).toBeTruthy();username='second';await page.evaluate(()=>window.dispatchEvent(new Event('nestly-session-changed')));await expect(page.getByText('SECOND-CODE',{exact:true})).toBeVisible();release?.();await expect(page.getByText('PRIVATE-OLD-CODE',{exact:true})).toHaveCount(0);
});
