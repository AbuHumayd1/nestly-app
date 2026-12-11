import {test,expect,Page} from '@playwright/test';
import {readFile} from 'node:fs/promises';
import {readFileSync} from 'node:fs';
const fixture=JSON.parse(readFileSync('../backend/phase6-fixtures.json','utf8'));
async function login(page:Page,role:string){
 const s=await (await page.request.get('/api/v1/session/')).json();
 const r=await page.request.post('/api/v1/session/',{headers:{'X-CSRFToken':s.csrf},data:{username:'phase6-'+role,password:'phase6-test-only'}});
 expect(r.status()).toBe(200);
}
async function pdf(page:Page,name:string){
 const pending=page.waitForEvent('download');await page.getByRole('link',{name,exact:true}).click();
 const download=await pending;const path=await download.path();expect(path).toBeTruthy();
 expect((await readFile(path!)).subarray(0,5).toString()).toBe('%PDF-');expect(download.suggestedFilename()).toMatch(/\.pdf$/);
}
test('mobile refund request, independent review and real PDF downloads',async({page})=>{
 await login(page,'customer');await page.goto('/refunds');
 await page.getByLabel('Paid order').selectOption(fixture.orders.refund);
 await page.getByLabel('Reason',{exact:true}).fill('Unprepared order no longer needed');
 await page.getByRole('button',{name:'Request refund',exact:true}).click();
 await expect(page.getByRole('status')).toContainText('Refund requested');
 await expect(page.getByRole('button',{name:'Approve simulated refund'})).toHaveCount(0);
 await login(page,'reviewer');await page.reload();
 await page.getByLabel('Reviewed policy decision').fill('Reviewed full unprepared refund. Restore reserved inventory.');
 await page.getByLabel('Stock disposition').selectOption('restock');
 await page.getByRole('button',{name:'Approve simulated refund'}).click();
 await expect(page.getByRole('heading',{name:/simulated/})).toBeVisible();
 await pdf(page,'Simulated refund receipt (PDF)');
 await login(page,'customer');await page.reload();await pdf(page,'Simulated refund receipt (PDF)');
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
});
test('automatic dispatch, independent settlement approval and ledger downloads',async({page})=>{
 test.setTimeout(60_000);
 await login(page,'operations');await page.goto('/finance');
 await page.getByRole('combobox',{name:'Campus',exact:true}).selectOption(fixture.campus);
 await expect(page.getByText(/0 discrepancies/)).toBeVisible();
 await expect(page.getByRole('link',{name:'Account sign in',exact:true})).toHaveCount(0);
 await pdf(page,'ledger report (PDF)');await pdf(page,'reconciliation report (PDF)');
 await page.getByRole('button',{name:'Run Saver dispatch now'}).click();
 await expect(page.getByRole('status')).toContainText('2 Saver deliveries assigned.');
 await page.reload();await page.getByRole('combobox',{name:'Campus',exact:true}).selectOption(fixture.campus);
 await page.getByRole('button',{name:"Generate last week's settlements"}).click();
 await expect(page.getByRole('heading',{name:/merchant ·/})).toBeVisible();
 await page.getByRole('button',{name:'Approve simulation'}).first().click();
 await expect(page.getByRole('status')).toContainText('Separate approver required.');
 await login(page,'reviewer');await page.reload();
 await page.getByRole('combobox',{name:'Campus',exact:true}).selectOption(fixture.campus);
 await page.getByRole('button',{name:'Approve simulation'}).first().click();
 await page.getByRole('button',{name:'Simulate settlement'}).first().click();
 const download=page.waitForEvent('download');
 await page.getByRole('link',{name:'Statement (PDF)',exact:true}).first().click();
 expect((await readFile((await (await download).path())!)).subarray(0,5).toString()).toBe('%PDF-');
});
test('family sponsor consents to a customer shared cart and sees only scoped records',async({page})=>{
 await login(page,'customer');await page.goto('/family');
 await page.getByLabel('Unpaid cart').selectOption(fixture.orders.sponsored);
 await page.getByLabel('Sponsor username').fill('phase6-sponsor');
 await page.getByRole('button',{name:'Consent and invite sponsor'}).click();
 await expect(page.getByRole('status')).toContainText('Saved');
 await login(page,'sponsor');await page.reload();
 await page.getByRole('button',{name:'Sponsor: consent to this purchase'}).click();
 await expect(page.getByText(/· accepted/)).toBeVisible();
 const orders=await (await page.request.get('/api/v1/orders/')).json();expect(orders.results).toHaveLength(0);
 await pdf(page,'Sponsor statement (PDF)');
 await page.getByRole('button',{name:'Withdraw consent'}).click();
 await expect(page.getByText(/· revoked/)).toBeVisible();
});
test('rewards show no signup grant, ambassador application and Pass stays inactive',async({page})=>{
 await login(page,'customer');await page.goto('/rewards');
 await expect(page.getByRole('heading',{name:'10 test points'})).toBeVisible();
 await page.getByRole('button',{name:'Apply with my profile'}).click();
 await expect(page.getByText(/phase6-customer · applied/)).toBeVisible();
 await expect(page.getByText(/Enrolment, pricing, eligibility and benefits are not enabled/)).toBeVisible();
 await pdf(page,'Activity report (PDF)');
 await login(page,'reviewer');await page.reload();
 await page.getByRole('button',{name:'Approve ambassador'}).click();
 await expect(page.getByText(/phase6-customer · approved/)).toBeVisible();
});
