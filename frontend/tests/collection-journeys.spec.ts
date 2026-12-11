import {test,expect} from '@playwright/test';
test('order history presents API dates, amount and payment state and can page without losing access to details',async({page})=>{
 const first={id:'11111111-1111-4111-8111-111111111111',state:'paid',item_name:'Test order item',merchant_name:'Test kitchen',other_items:2,created_at:'2026-12-02T23:45:00Z',total_kobo:125075};
 const second={id:'22222222-2222-4222-8222-222222222222',state:'cancelled',created_at:'2026-12-01T17:00:00Z',total_kobo:80000};
 await page.setViewportSize({width:320,height:800});
 await page.route('**/api/v1/session/',r=>r.fulfill({json:{authenticated:true,username:'Synthetic user',csrf:'test'}}));
 await page.route('**/api/v1/orders/**',r=>{
  const url=new URL(r.request().url());
  if(url.pathname.endsWith(first.id+'/'))return r.fulfill({json:{...first,payment_state:'verified',payment_mode:'test',lines:[{product_id:1,name:'Test order item',quantity:2,unit_kobo:60000}]}});
  return r.fulfill({json:url.searchParams.get('page')==='2'?{results:[second],next:null}:{results:[first],next:'/api/v1/orders/?page=2'}});
 });
 await page.goto('/orders');
 const firstRow=page.getByRole('button',{name:'View order 11111111'});
 await expect(firstRow).toContainText('3 Dec 2026');
 await expect(firstRow).toContainText('Test order item');
 await expect(firstRow).toContainText('Test kitchen');
 await expect(firstRow).toContainText('+ 2 more');
 await expect(firstRow).toContainText('1,250.75');
 await expect(firstRow).toContainText('Paid',{ignoreCase:true});
 await firstRow.click();
 await expect(page.locator('#order-detail')).toBeFocused();
 await expect(page.getByText('Test order item × 2')).toBeVisible();
 await expect(page.getByRole('link',{name:'Payment receipt (PDF)'})).toBeVisible();
 const paging=page.getByRole('navigation',{name:'Order history pages'});
 await paging.getByRole('button',{name:'Next'}).click();
 await expect(page.getByRole('button',{name:'View order 22222222'})).toContainText('Cancelled',{ignoreCase:true});
 await expect(paging.getByRole('button',{name:'Next'})).toBeDisabled();
 await paging.getByRole('button',{name:'Previous'}).click();
 await expect(firstRow).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
});

test('bundles show a total only after a delivery tariff is selected',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 await page.route('**/api/v1/**',r=>{
  const path=new URL(r.request().url()).pathname;
  if(path==='/api/v1/session/')return r.fulfill({json:{authenticated:true,username:'Synthetic user',csrf:'test'}});
  if(path==='/api/v1/campuses/')return r.fulfill({json:{results:[{slug:'test',name:'Synthetic campus'}]}});
  if(path.endsWith('/bundles/'))return r.fulfill({json:{results:[{id:7,version:1,name:'Synthetic study bundle',description:'Notebooks and pens',total_kobo:75000,available:true,items:[{name:'Notebook',quantity:2}]}]}});
  if(path.endsWith('/tariffs/'))return r.fulfill({json:{results:[{mode:'saver',fee_kobo:17000}]}});
  if(path.endsWith('/collection-points/'))return r.fulfill({json:{results:[{id:1,name:'Test gate'}]}});
  return r.fulfill({json:{results:[]}});
 });
 await page.goto('/services');
 const pack=page.getByRole('article').filter({hasText:'Synthetic study bundle'});
 await expect(pack.getByText(/920\.00/)).toBeVisible();
 await page.getByText('Delivery options',{exact:true}).click();
 await page.getByRole('combobox',{name:'Delivery preference'}).selectOption('');
 await expect(pack.getByText(/750\.00/)).toBeVisible();
 await expect(pack.getByText('Total',{exact:true})).toHaveCount(0);
 await expect(pack.getByRole('button',{name:'Reserve pack for myself'})).toBeDisabled();
});
