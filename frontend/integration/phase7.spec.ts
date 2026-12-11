import {test,expect,Page} from '@playwright/test';
import {readFileSync} from 'node:fs';
import {readFile} from 'node:fs/promises';
const fixture=JSON.parse(readFileSync('../backend/phase7-fixtures.json','utf8'));
async function login(page:Page,role:string){
 const s=await (await page.request.get('/api/v1/session/')).json();
 expect((await page.request.post('/api/v1/session/',{headers:{'X-CSRFToken':s.csrf},data:{username:'phase7-'+role,password:'phase7-test-only'}})).status()).toBe(200);
}
async function open(page:Page){await page.goto('/services');await page.getByLabel('Campus',{exact:true}).selectOption(fixture.campus)}
async function pdf(page:Page,name:string){const pending=page.waitForEvent('download');await page.getByRole('link',{name,exact:true}).click();const path=await (await pending).path();expect((await readFile(path!)).subarray(0,5).toString()).toBe('%PDF-')}
test('approved artwork and Inter, bundle reservation and replay on mobile',async({page})=>{
 await login(page,'customer');await open(page);
 await expect(page.getByRole('img',{name:'Nestly',exact:true})).toBeVisible();
 await page.evaluate(()=>document.fonts.ready);expect(await page.locator('body').evaluate(e=>getComputedStyle(e).fontFamily)).toContain('Inter');
 await page.getByRole('button',{name:'Reserve pack for myself'}).click();
 await expect(page.getByRole('status')).toContainText('Reserved order');
 const first=await page.getByRole('status').textContent();
 await page.getByRole('button',{name:'Reserve pack for myself'}).click();
 await expect(page.getByRole('status')).toHaveText(first!);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
});
test('private sourcing request, operations assignment, merchant quote and customer acceptance',async({page})=>{
 test.setTimeout(60_000);
 await login(page,'customer');await open(page);
 await page.getByLabel('What do you need?').fill('Lecture supplies for a care pack');
 await page.getByRole('button',{name:'Send request',exact:true}).click();
 await expect(page.getByRole('status')).toContainText('Request recorded');
 await login(page,'operations');await page.reload();
 await page.getByRole('button',{name:'Assign merchant',exact:true}).click();
 await expect(page.getByRole('status')).toContainText('Request updated');
 await login(page,'merchant');await page.reload();
 await page.getByText('Prepare a catalogue-backed quote',{exact:true}).click();
 const quoteForm=page.locator('details').filter({has:page.getByText('Prepare a catalogue-backed quote',{exact:true})});
 await quoteForm.getByLabel('Quantity for Lecture supplies').fill('2');
 await expect(quoteForm.getByLabel('Quantity for Lecture supplies')).toHaveValue('2');
 await quoteForm.getByLabel('Quote valid until').fill(new Date(Date.now()+86_400_000).toISOString().slice(0,16));
 await quoteForm.getByRole('button',{name:'Offer quote',exact:true}).click();
 await expect(page.getByText('Quote offered. Stock remains unreserved.')).toBeVisible();
 await login(page,'customer');await page.reload();
 await pdf(page,'Request / quote (PDF)');
 await page.getByRole('button',{name:'Accept quote and reserve'}).click();
 await expect(page.getByRole('status')).toContainText('Quote reserved as order');
});
test('Care invitation requires recipient consent before a gift reservation',async({page})=>{
 await login(page,'customer');await open(page);
 await page.getByText('Send a gift',{exact:true}).click();
 await page.getByRole('combobox',{name:'Gift bundle',exact:true}).selectOption({label:'Study Care · ₦150.00'});
 await page.getByLabel('Recipient username',{exact:true}).fill('phase7-recipient');
 await page.getByLabel('Gift message (optional)').fill('Good luck with your studies');
 await page.getByRole('button',{name:'Send gift invitation'}).click();
 await expect(page.getByRole('status')).toContainText('Gift invitation sent');
 await expect(page.getByRole('button',{name:'Reserve accepted gift'})).toHaveCount(0);
 await login(page,'recipient');await page.reload();
 await page.getByRole('button',{name:'Accept gift at selected point'}).click();
 await expect(page.getByRole('status')).toContainText('Recipient consent recorded');
 await pdf(page,'Gift record (PDF)');
 await login(page,'customer');await page.reload();
 await page.getByText('Delivery options',{exact:true}).click();
 await page.getByLabel('Delivery preference',{exact:true}).selectOption('saver');
 await page.getByRole('button',{name:'Reserve accepted gift'}).click();
 await expect(page.getByRole('status')).toContainText('Gift reserved');
});
test('permitted parcel enquiry requires recipient consent and stays outside dispatch/payment',async({page})=>{
 await login(page,'customer');await open(page);
 await page.getByRole('button',{name:'Parcel enquiry',exact:true}).click();
 await page.getByLabel('Parcel recipient username').fill('phase7-recipient');
 await page.getByLabel('What do you need?').fill('Sealed textbooks for review');
 await page.getByRole('button',{name:'Send request',exact:true}).click();
 await expect(page.getByRole('status')).toContainText('Request recorded');
 await login(page,'recipient');await page.reload();
 await page.getByRole('button',{name:'Consent to parcel enquiry'}).click();
 await expect(page.getByRole('status')).toContainText('Request updated');
 await login(page,'operations');await page.reload();
 await page.getByLabel('Parcel policy review note').fill('Declared textbooks fit the permitted contents. No dispatch approved.');
 await page.getByRole('button',{name:'Record eligible enquiry'}).click();
 await expect(page.getByRole('heading',{name:/Parcel enquiry #.*eligible/})).toBeVisible();
 await page.getByRole('button',{name:'Parcel enquiry',exact:true}).click();
 await expect(page.getByText(/No shipping or price is promised/)).toBeVisible();
 const policy=await (await page.request.get('/api/v1/campuses/'+fixture.campus+'/extended-policy/')).json();expect(policy.dispatch_enabled).toBe(false);
});
