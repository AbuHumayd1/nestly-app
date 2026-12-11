import {expect,test} from '@playwright/test';

const campus={id:1,slug:'test',name:'A synthetic campus with an unusually long school and site name'};
const order='9c5311c5-44a8-4cfb-98a9-a19b57efcc58';
const session={authenticated:true,username:'synthetic-student',csrf:'test'};

test('runner queue stays primary and exposes only the matching availability action',async({page})=>{
 await page.setViewportSize({width:320,height:740});
 await page.addInitScript(()=>localStorage.setItem('nestly-theme','dark'));
 const changes:boolean[]=[];
 let available=true;
 await page.route('**/api/v1/**',r=>{
  const req=r.request(),path=new URL(req.url()).pathname;
  if(path.endsWith('/session/'))return r.fulfill({json:session});
  if(path.endsWith('/campuses/'))return r.fulfill({json:{results:[campus]}});
  if(path.endsWith('/runner/')){
   if(req.method()==='POST'){available=req.postDataJSON().available;changes.push(available);}
   return r.fulfill({json:{id:1,username:'Queue runner',verified:true,available}});
  }
  if(path.endsWith('/deliveries/'))return r.fulfill({json:{results:[{id:1,order,point_name:'Main gate',runner:1,state:'assigned',version:4}]}});
  if(path.endsWith('/collection-points/'))return r.fulfill({json:{enabled:true,results:[{id:1,name:'Main gate'}]}});
  return r.fulfill({json:{results:[]}});
 });
 await page.goto('/delivery');
 await page.getByRole('button',{name:/^runner$/i}).click();
 await page.getByLabel('Campus',{exact:true}).selectOption('test');
 const queue=page.getByRole('heading',{name:'Delivery queue'}).locator('..').locator('..').locator('..');
 await expect(queue.getByText('Main gate')).toBeVisible();
 const availability=queue.getByRole('group',{name:'Runner availability'});
 await expect(availability.getByText('Online',{exact:true})).toBeVisible();
 await expect(availability.getByRole('button',{name:'Go online'})).toHaveCount(0);
 await availability.getByRole('button',{name:'Go offline'}).focus();
 await page.keyboard.press('Enter');
 await expect(availability.getByText('Offline',{exact:true})).toBeVisible();
 await expect(availability.getByRole('button',{name:'Go offline'})).toHaveCount(0);
 await availability.getByRole('button',{name:'Go online'}).click();
 await expect(availability.getByText('Online',{exact:true})).toBeVisible();
 expect(changes).toEqual([false,true]);
 await expect(page.getByRole('navigation',{name:'Workspace navigation'})).toBeVisible();
 await expect(page.getByRole('navigation',{name:'Student navigation'})).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(320);
});

test('refund controls recognise the real order and submit a multiline reason unchanged',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 let request:unknown;
 const reason='One item arrived damaged.\nThe second line documents the issue.';
 await page.route('**/api/v1/**',r=>{
  const req=r.request(),path=new URL(req.url()).pathname;
  if(path.endsWith('/session/'))return r.fulfill({json:session});
  if(path.endsWith('/orders/'))return r.fulfill({json:{results:[{id:order,state:'paid',created_at:'2026-12-05T12:00:00Z',merchant_name:'Garden Kitchen',item_name:'Vegetable rice',other_items:1,total_kobo:125000}]}});
  if(path.endsWith(`/orders/${order}/`))return r.fulfill({json:{id:order,lines:[{name:'Vegetable rice',quantity:2},{name:'Pepper stew',quantity:1}]}});
  if(path.endsWith('/refunds/')&&req.method()==='POST'){request=req.postDataJSON();return r.fulfill({json:{id:3,state:'requested'}});}
  return r.fulfill({json:{results:[]}});
 });
 await page.goto('/refunds');
 await expect(page.getByLabel('Paid order').locator('option')).toContainText('Vegetable rice + 1 more');
 await expect(page.getByText('Pepper stew',{exact:true})).toBeVisible();
 const field=page.getByRole('textbox',{name:'Reason',exact:true});
 expect(await field.evaluate(el=>el.tagName)).toBe('TEXTAREA');
 await field.fill(reason);
 await page.getByRole('button',{name:'Request refund',exact:true}).click();
 await expect(page.getByRole('status')).toContainText('Refund requested');
 expect(request).toMatchObject({order,reason,amount_kobo:125000});
});
