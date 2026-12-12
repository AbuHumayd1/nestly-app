import {test,expect,APIRequestContext} from '@playwright/test';
import {readFileSync} from 'node:fs';
const fixture=JSON.parse(readFileSync('../backend/phase6-fixtures.json','utf8'));
async function write(owner:APIRequestContext,path:string,data:object){const session=await (await owner.get('/api/v1/session/')).json();return owner.post(path,{headers:{'X-CSRFToken':session.csrf},data})}
async function prepare(owner:APIRequestContext){
 const login=await write(owner,'/api/v1/session/',{username:'phase6-customer',password:'phase6-test-only'});expect(login.status()).toBe(200);
 const products=await (await owner.get('/api/v1/campuses/'+fixture.campus+'/products/')).json();
 const created=await write(owner,'/api/v1/orders/',{campus:fixture.campus,idempotency_key:crypto.randomUUID(),lines:[{product:products.results[0].id,quantity:1}]});expect(created.status()).toBe(201);const order=await created.json();
 const response=await write(owner,'/api/v1/orders/'+order.id+'/payment-links/',{});expect(response.status()).toBe(201);return {order,link:await response.json()};
}
test('anonymous family payment settles once, produces private owner PDF and remains revocable after payment',async({page,playwright})=>{
 const owner=await playwright.request.newContext({baseURL:'http://127.0.0.1:3000'});
 try{
  const {order,link}=await prepare(owner);await page.goto('/pay#'+link.token);await expect(page).toHaveURL('http://127.0.0.1:3000/pay');await expect(page.locator('main')).not.toContainText('phase6-customer');
  await expect(page.getByRole('checkbox',{name:'I consent to simulate paying for this order.'})).toBeVisible();
  const identity=await (await page.request.get('/api/v1/session/')).json();expect(identity.authenticated).toBe(false);
  await page.getByRole('checkbox',{name:'I consent to simulate paying for this order.'}).check();const pending=page.waitForRequest(r=>r.url().endsWith('/payment-links/simulate/'));await page.getByRole('button',{name:'Simulate payment',exact:true}).click();const request=await pending;
  await expect(page.getByRole('heading',{name:'Simulated payment recorded'})).toBeVisible();
  const recorded=await (await owner.get('/api/v1/orders/'+order.id+'/')).json();expect(recorded.state).toBe('paid');expect(recorded.payment_state).toBe('verified');expect(recorded.total_kobo).toBe(order.total_kobo);
  const receipt=await owner.get('/api/v1/orders/'+order.id+'/documents/receipt.pdf');expect(receipt.status()).toBe(200);expect((await receipt.body()).subarray(0,5).toString()).toBe('%PDF-');
  const csrf=await (await page.request.get('/api/v1/payment-links/session/')).json();const replay=await page.request.post('/api/v1/payment-links/simulate/',{headers:{'X-CSRFToken':csrf.csrf},data:request.postDataJSON()});expect(replay.status()).toBe(200);expect(replay.headers()['cache-control']).toBe('private, no-store');
  expect((await write(owner,'/api/v1/payment-links/'+link.id+'/revoke/',{})).status()).toBe(200);
  const denied=await page.request.post('/api/v1/payment-links/simulate/',{headers:{'X-CSRFToken':csrf.csrf},data:request.postDataJSON()});expect(denied.status()).toBe(404);
  expect((await (await owner.get('/api/v1/orders/'+order.id+'/')).json()).state).toBe('paid');
 }finally{await owner.dispose()}
});
test('revoked guest link reveals no order and cannot change a reservation',async({page,playwright})=>{
 const owner=await playwright.request.newContext({baseURL:'http://127.0.0.1:3000'});
 try{const {order,link}=await prepare(owner);expect((await write(owner,'/api/v1/payment-links/'+link.id+'/revoke/',{})).status()).toBe(200);const resolved=page.waitForResponse(r=>r.url().endsWith('/payment-links/resolve/'));await page.goto('/pay#'+link.token);expect((await resolved).status()).toBe(404);await expect(page.locator('main').getByRole('alert')).toContainText('unavailable');await expect(page.getByRole('button',{name:'Simulate payment',exact:true})).toHaveCount(0);expect((await (await owner.get('/api/v1/orders/'+order.id+'/')).json()).state).toBe('pending');expect((await write(owner,'/api/v1/orders/'+order.id+'/',{})).status()).toBe(200)}finally{await owner.dispose()}
});
