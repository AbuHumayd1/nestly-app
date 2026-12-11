import {test,expect} from '@playwright/test';
test('delivery auto-selects single choices and remembers campus',async({page})=>{
 const order='11111111-1111-4111-8111-111111111111';
 await page.route('**/api/v1/campuses/',r=>r.fulfill({json:{results:[{id:1,slug:'test',name:'Test campus'}]}}));
 await page.route('**/api/v1/campuses/test/collection-points/',r=>r.fulfill({json:{enabled:true,results:[{id:7,name:'Main gate'}]}}));
 await page.route('**/api/v1/orders/',r=>r.fulfill({json:{results:[{id:order,state:'paid',campus:1}]}}));
 await page.route('**/api/v1/session/',r=>r.fulfill({json:{authenticated:true,csrf:'test'}}));
 await page.route('**/api/v1/deliveries/?*',r=>r.fulfill({json:{results:[],next:null}}));
 await page.route('**/api/v1/deliveries/',r=>{expect(r.request().postDataJSON()).toEqual({order,point:7});return r.fulfill({status:201,json:{id:1}})});
 await page.goto('/delivery');
 await page.getByLabel('Campus',{exact:true}).selectOption('test');
 await expect(page.getByRole('button',{name:'Main gate'})).toHaveAttribute('aria-pressed','true');
 await page.getByRole('button',{name:'Request delivery'}).click();
 await expect(page.getByRole('status')).toHaveText('Delivery requested.');
 await page.reload();
 await expect(page.getByLabel('Campus',{exact:true})).toHaveValue('test');
 await expect(page.getByRole('button',{name:'Request delivery'})).toBeEnabled();
 await expect(page.getByLabel('Exception note')).toHaveCount(0);
});
test('PWA manifest and icons are served',async({request,page})=>{
 const response=await request.get('/manifest.webmanifest');
 expect(response.ok()).toBeTruthy();
 const manifest=await response.json();
 expect(manifest.display).toBe('standalone');
 for(const icon of manifest.icons){const r=await request.get(icon.src);expect(r.ok()).toBeTruthy();expect(r.headers()['content-type']).toContain('image/png')}
 await page.goto('/');
 await expect(page.getByRole('button',{name:'Add Nestly to your phone'})).toBeVisible();
});
