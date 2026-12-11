import {test,expect} from '@playwright/test';
test('checkout retries reuse key and order can be cancelled',async({page})=>{
 const id='11111111-1111-4111-8111-111111111111';
 const order={id,state:'pending',total_kobo:125000,expires_at:'2026-12-02T18:00:00Z',payment_reference:'test-reference',lines:[{product_id:1,name:'Rice',quantity:1,unit_kobo:125000}]};
 let firstKey='',attempts=0;
 await page.route('**/api/v1/campuses/',r=>r.fulfill({json:{results:[{id:1,name:'Test Campus',slug:'test'}]}}));
 await page.route('**/api/v1/campuses/test/products/?*',r=>r.fulfill({json:{results:[{id:1,name:'Rice',description:'Meal',merchant:1,merchant_name:'Seller',price_kobo:125000,image:null,featured:false}],next:null}}));
 await page.route('**/api/v1/session/',r=>r.fulfill({json:{authenticated:true,csrf:'test'}}));
 await page.route('**/api/v1/orders/',r=>{
  if(r.request().method()==='GET')return r.fulfill({json:{results:[order]}});
  const data=r.request().postDataJSON();
  expect(data.lines).toEqual([{product:1,quantity:1}]);
  expect(data.campus).toBe('test');
  attempts++;
  if(attempts===1){firstKey=data.idempotency_key;return r.fulfill({status:503,json:{detail:'Temporary failure'}})}
  expect(data.idempotency_key).toBe(firstKey);
  return r.fulfill({status:201,json:order});
 });
 await page.route('**/api/v1/orders/'+id+'/',r=>r.fulfill({json:{...order,state:r.request().method()==='POST'?'cancelled':'pending'}}));
 await page.route('**/api/v1/campuses/test/tariffs/',r=>r.fulfill({json:{results:[]}}));
 await page.route('**/api/v1/campuses/test/collection-points/',r=>r.fulfill({json:{enabled:true,results:[]}}));
 await page.goto('/store');
 await page.getByRole('combobox',{name:'Campus',exact:true}).selectOption('test');
 await page.getByRole('button',{name:'Add Rice to cart'}).click();
 await page.getByText('Review checkout without leaving the catalogue',{exact:true}).click();
 await page.getByRole('button',{name:'Reserve order'}).click();
 await expect(page.getByRole('alert').filter({hasText:'Temporary failure'})).toBeVisible();
 await page.getByRole('button',{name:'Reserve order'}).click();
 await expect(page.locator('.commerce-reserved').getByRole('status')).toHaveText('Your reservation is recorded.');
 await page.getByRole('link',{name:'View your order'}).click();
 await expect(page.getByRole('heading',{name:'Order details',exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Cancel unpaid order'}).click();
 await expect(page.getByRole('button',{name:'Cancel unpaid order'})).toHaveCount(0);
 expect(attempts).toBe(2);
});
