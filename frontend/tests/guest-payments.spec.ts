import {test,expect,Page} from '@playwright/test';
// Mocked responses must not be bypassed by a newly activated service worker.
test.use({serviceWorkers:'block'});
const token='a'.repeat(43),receipt='11111111-1111-4111-8111-111111111111';
const quote=()=>({amount_kobo:125000,currency:'NGN',expires_at:new Date(Date.now()+600000).toISOString(),environment:'simulation',simulation_enabled:true});
async function api(page:Page,options:{invalid?:boolean;disabled?:boolean;retry?:boolean;malformed?:boolean}={}){
 const payments:Record<string,unknown>[]=[];
 await page.route('**/api/v1/**',route=>{
  const request=route.request(),path=new URL(request.url()).pathname;
  if(path==='/api/v1/payment-links/session/')return route.fulfill({json:{csrf:'guest-csrf',environment:'simulation'}});
  if(path==='/api/v1/payment-links/resolve/'){
   expect(request.url()).not.toContain(token);expect(request.postDataJSON()).toEqual({token});
   return options.invalid?route.fulfill({status:404,json:{detail:'Payment link unavailable.'}}):route.fulfill({json:{...quote(),simulation_enabled:!options.disabled,...options.malformed?{amount_kobo:1.5}:{}}});
  }
  if(path==='/api/v1/payment-links/simulate/'){
   payments.push(request.postDataJSON());expect(request.headers()['x-csrftoken']).toBe('guest-csrf');
   if(options.retry&&payments.length===1)return route.abort('failed');
   return route.fulfill({json:{state:'paid',amount_kobo:125000,currency:'NGN',receipt,environment:'simulation'}});
  }
  return route.fulfill({json:path==='/api/v1/session/'?{authenticated:false,csrf:'session-csrf'}:{results:[],next:null}});
 });
 return payments;
}
for(const theme of ['light','dark'])for(const width of [320,390,1440]){
 test(`guest payment has explicit consent and private fixed amount: ${theme} ${width}`,async({page})=>{
  await page.setViewportSize({width,height:860});await page.addInitScript(t=>localStorage.setItem('nestly-theme',t),theme);
  const payments=await api(page);await page.goto('/pay#'+token);await expect(page).toHaveURL('http://127.0.0.1:3000/pay');
  await expect(page.getByRole('heading',{name:'Help with an order'})).toBeVisible();
  const button=page.getByRole('button',{name:'Simulate payment',exact:true});await expect(button).toBeDisabled();
  await expect(page.getByText('No account is required. No real money is collected or transferred.')).toBeVisible();
  await expect(page.locator('meta[name="referrer"]')).toHaveAttribute('content','no-referrer');
  await expect(page.getByRole('navigation',{name:'Student navigation'})).toHaveCount(0);
  expect((await button.boundingBox())!.height).toBeGreaterThanOrEqual(44);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.getByRole('checkbox',{name:'I consent to simulate paying for this order.'}).check();
  await button.focus();await expect(button).toBeFocused();
  await page.screenshot({path:`test-results/guest-payments/${theme}-${width}.png`,fullPage:true});await button.click();
  await expect(page.getByRole('heading',{name:'Simulated payment recorded'})).toBeFocused();
  expect(payments).toHaveLength(1);expect(Object.keys(payments[0]).sort()).toEqual(['consent','idempotency_key','token']);expect(payments[0].token).toBe(token);
  expect(await page.evaluate(()=>JSON.stringify({...localStorage,...sessionStorage}))).not.toContain(token);
 });
}
test('an uncertain response retries the same payment key',async({page})=>{
 const payments=await api(page,{retry:true});await page.goto('/pay#'+token);await page.getByRole('checkbox').check();await page.getByRole('button',{name:'Simulate payment',exact:true}).click();
 await expect(page.locator('main').getByRole('alert')).toContainText('Retry to check the same simulated payment');await page.getByRole('button',{name:'Simulate payment',exact:true}).click();await expect(page.getByRole('heading',{name:'Simulated payment recorded'})).toBeVisible();expect(payments).toHaveLength(2);expect(payments[0].idempotency_key).toBe(payments[1].idempotency_key);
});
for(const options of [{invalid:true},{disabled:true},{malformed:true}])test('unavailable/disabled/malformed payment link cannot collect '+JSON.stringify(options),async({page})=>{
 const payments=await api(page,options);await page.goto('/pay#'+token);
 if(options.disabled)await expect(page.locator('main').getByRole('status')).toContainText('not enabled');else await expect(page.locator('main').getByRole('alert')).toContainText('unavailable');
 await expect(page.getByRole('button',{name:'Simulate payment',exact:true})).toHaveCount(0);expect(payments).toEqual([]);
});
test('missing capability asks for a new link without an account form',async({page})=>{
 await api(page);await page.goto('/pay');await expect(page.locator('main').getByRole('alert')).toContainText('unavailable');await expect(page.locator('main input')).toHaveCount(0);
});
test('account refresh does not discard a guest capability or change its attribution',async({page})=>{
 const payments=await api(page);await page.goto('/pay#'+token);await page.getByRole('checkbox').check();
 await page.route('**/api/v1/session/',route=>route.fulfill({json:{authenticated:true,username:'other-account',csrf:'session-csrf'}}));await page.evaluate(()=>window.dispatchEvent(new Event('nestly-session-changed')));
 await expect(page.getByRole('heading',{name:'Help with an order'})).toBeVisible();await page.getByRole('button',{name:'Simulate payment',exact:true}).click();await expect(page.getByRole('heading',{name:'Simulated payment recorded'})).toBeVisible();expect(payments[0].token).toBe(token);
});
test('student creates, copies and revokes a separate guest payment capability',async({page})=>{
 const order='22222222-2222-4222-8222-222222222222',id='33333333-3333-4333-8333-333333333333';let created=false,revoked=false;
 await page.addInitScript(()=>{Object.defineProperty(navigator,'share',{value:undefined});Object.defineProperty(navigator,'clipboard',{value:{writeText:async(s:string)=>{(window as Window&{copied?:string}).copied=s}}})});
 await page.route('**/api/v1/**',route=>{const req=route.request(),p=new URL(req.url()).pathname;
  if(p==='/api/v1/session/')return route.fulfill({json:{authenticated:true,username:'student',csrf:'owner-csrf'}});
  if(p===`/api/v1/orders/${order}/payment-links/`){if(req.method()==='POST'){created=true;expect(req.postDataJSON()).toEqual({});return route.fulfill({status:201,json:{id,state:'active',expires_at:quote().expires_at,token,environment:'simulation'}})}return route.fulfill({json:{results:[]}})}
  if(p===`/api/v1/payment-links/${id}/revoke/`){revoked=true;return route.fulfill({json:{id,state:'revoked'}})}
  const record={id:order,state:'pending',total_kobo:125000,expires_at:quote().expires_at,lines:[]};return route.fulfill({json:p===`/api/v1/orders/${order}/`?record:{results:[record],next:null}});
 });
 await page.goto('/orders?order='+order);await page.getByRole('button',{name:'Create simulated payment link'}).click();await expect(page.getByLabel('Private payment link',{exact:true})).toHaveValue('http://127.0.0.1:3000/pay#'+token);
 await page.getByRole('button',{name:'Share payment link',exact:true}).click();expect(await page.evaluate(()=>(window as Window&{copied?:string}).copied)).toBe('http://127.0.0.1:3000/pay#'+token);
 await page.getByRole('button',{name:'Revoke payment link',exact:true}).click();await expect(page.getByLabel('Private payment link',{exact:true})).toHaveCount(0);expect(created&&revoked).toBe(true);
});

test('client expiry closes the confirmation form without issuing a payment',async({page})=>{
 await page.clock.install({time:Date.now()});const payments=await api(page);await page.goto('/pay#'+token);await expect(page.getByRole('checkbox')).toBeVisible();
 await page.clock.fastForward('10:02');await expect(page.locator('main').getByRole('status')).toContainText('expired');await expect(page.getByRole('button',{name:'Simulate payment',exact:true})).toHaveCount(0);expect(payments).toEqual([]);
});

test('a CSRF rotation refreshes once with the original immutable payment key',async({page})=>{
 const payments=await api(page);let rejected=false;
 await page.route('**/api/v1/payment-links/simulate/',async route=>{
  if(!rejected){rejected=true;payments.push(route.request().postDataJSON());return route.fulfill({status:403,json:{detail:'CSRF cookie rotated'}})}
  return route.fallback();
 });
 await page.goto('/pay#'+token);await page.getByRole('checkbox').check();await page.getByRole('button',{name:'Simulate payment',exact:true}).click();await expect(page.getByRole('heading',{name:'Simulated payment recorded'})).toBeVisible();expect(payments).toHaveLength(2);expect(payments[0].idempotency_key).toBe(payments[1].idempotency_key);
});
