import {test,expect} from '@playwright/test';

// These cases use intercepted API fixtures. Genuine PWA/offline specs retain service workers.
test.use({serviceWorkers:'block'});

const campus={id:1,name:'Test Campus',slug:'test'};
const meal={id:1,name:'Rice',description:'Meal',category:'eats',merchant:1,merchant_name:'Seller',price_kobo:125000,image:null,featured:false};
async function fixtures(page:import('@playwright/test').Page,authenticated:boolean,roles:string[]=[]){
 await page.route('**/api/v1/session/',r=>r.fulfill({json:{authenticated,csrf:'test',username:authenticated?'qa':null,roles}}));
 await page.route('**/api/v1/campuses/',r=>r.fulfill({json:{results:[campus],next:null}}));
 await page.route('**/api/v1/campuses/test/products/?*',r=>r.fulfill({json:{results:[meal],next:null}}));
 await page.route('**/api/v1/campuses/test/merchants/?*',r=>r.fulfill({json:{results:[],next:null}}));
}
test('disabled delivery does not request tariffs or block a non-delivery reservation',async({page})=>{
 await fixtures(page,true,['customer']);
 let tariffs=0;
 await page.route('**/api/v1/campuses/test/tariffs/',r=>{tariffs++;return r.fulfill({status:404,json:{detail:'Not found'}})});
 await page.route('**/api/v1/campuses/test/collection-points/',r=>r.fulfill({json:{enabled:false,results:[]}}));
 await page.route('**/api/v1/orders/',r=>{expect(r.request().postDataJSON()).not.toHaveProperty('delivery');return r.fulfill({status:201,json:{id:'11111111-1111-4111-8111-111111111111',total_kobo:125000,lines:[]}})});
 await page.goto('/store');
 await page.getByRole('combobox',{name:'Campus',exact:true}).selectOption('test');
 await page.getByRole('button',{name:'Add Rice to cart'}).click();
 await page.getByText('Review checkout without leaving the catalogue',{exact:true}).click();
 await expect(page.getByText('Campus delivery is unavailable. You can still reserve without delivery.')).toBeVisible();
 await page.getByRole('button',{name:'Reserve order'}).click();
 await expect(page.getByText('Your reservation is recorded.')).toBeVisible();
 expect(tariffs).toBe(0);
});
test('unexpected tariff failure remains blocked and retryable',async({page})=>{
 await fixtures(page,true,['customer']);
 await page.route('**/api/v1/campuses/test/collection-points/',r=>r.fulfill({json:{enabled:true,results:[{id:1,name:'Gate'}]}}));
 await page.route('**/api/v1/campuses/test/tariffs/',r=>r.fulfill({status:503,json:{detail:'Unavailable'}}));
 await page.goto('/store');
 await page.getByRole('combobox',{name:'Campus',exact:true}).selectOption('test');
 await page.getByRole('button',{name:'Add Rice to cart'}).click();
 await page.getByText('Review checkout without leaving the catalogue',{exact:true}).click();
 await expect(page.getByRole('button',{name:'Retry delivery information'})).toBeVisible();
 await expect(page.getByRole('button',{name:'Reserve order'})).toBeDisabled();
 await expect(page.getByText('Not confirmed',{exact:true})).toBeVisible();
 await expect(page.getByText('Pending',{exact:true})).toBeVisible();
 await page.unroute('**/api/v1/campuses/test/tariffs/');
 await page.route('**/api/v1/campuses/test/tariffs/',r=>r.fulfill({json:{results:[{mode:'saver',fee_kobo:2000}]}}));
 await page.getByRole('button',{name:'Retry delivery information'}).click();
 await expect(page.getByRole('button',{name:'Reserve order'})).toBeEnabled();
});
test('guest can find appearance and intentional orders state',async({page})=>{
 await fixtures(page,false);
 await page.emulateMedia({colorScheme:'light'});
 await page.goto('/account');
 const appearance=page.getByRole('region',{name:'Appearance'});
 const control=appearance.getByRole('switch',{name:'Dark mode'});
 await expect(control).toHaveAttribute('aria-checked','false');
 await control.focus();
 await page.keyboard.press('Space');
 await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
 await page.reload();
 await expect(control).toHaveAttribute('aria-checked','true');
 await appearance.getByRole('button',{name:'Follow device appearance'}).click();
 await expect(page.locator('html')).toHaveAttribute('data-theme','light');
 await page.emulateMedia({colorScheme:'dark'});
 await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
 await page.goto('/orders');
 const cta=page.getByRole('link',{name:'Sign in',exact:true});
 await expect(cta).toBeVisible();
 await expect(page.getByRole('heading',{name:'History'})).toHaveCount(0);
 await expect(cta).toHaveAttribute('href','/account?next=/orders');
 for (const scheme of ['dark','light'] as const) {
  await page.emulateMedia({colorScheme:scheme});
  await expect(page.locator('html')).toHaveAttribute('data-theme',scheme);
  const ratio=await cta.evaluate(el=>{
   const styles=getComputedStyle(el);
   const lum=(color:string)=>(color.match(/[\d.]+/g)||[]).slice(0,3).map(v=>{
     const n=Number(v)/255; return n<=.04045?n/12.92:((n+.055)/1.055)**2.4;
   }).reduce((sum,n,i)=>sum+n*[.2126,.7152,.0722][i],0);
   const fg=lum(styles.color),bg=lum(styles.backgroundColor);
   return (Math.max(fg,bg)+.05)/(Math.min(fg,bg)+.05);
  });
  expect(ratio,scheme+' Orders CTA contrast').toBeGreaterThanOrEqual(4.5);
  await cta.focus();
  await expect(cta).toBeFocused();
 }
});
test('workspace entry points are scoped to active roles',async({page})=>{
 await fixtures(page,true,['merchant','runner']);
 await page.goto('/account');
 await expect(page.getByRole('link',{name:'Merchant workspace'})).toBeVisible();
 await expect(page.getByRole('link',{name:'Delivery workspace'})).toBeVisible();
 await expect(page.getByRole('link',{name:'Reconciliation'})).toHaveCount(0);
});


test('guest Services provides sign-in actions without loading private activity',async({page})=>{
 await fixtures(page,false);
 let privateReads=0;
 await page.route('**/api/v1/service-requests/**',r=>{privateReads++;return r.fulfill({status:403,json:{detail:'Private'}})});
 await page.route('**/api/v1/gifts/**',r=>{privateReads++;return r.fulfill({status:403,json:{detail:'Private'}})});
 await page.route('**/api/v1/campuses/test/**',r=>r.fulfill({json:{results:[],enabled:false,merchants:[],next:null}}));
 await page.goto('/services');
 await expect(page.getByRole('link',{name:'Sign in to make a request'})).toHaveAttribute('href','/account?next=/services');
 await expect(page.getByRole('link',{name:'Sign in to view gifts'})).toBeVisible();
 await expect(page.getByRole('link',{name:'Sign in to view requests'})).toBeVisible();
 await expect(page.getByRole('button',{name:'Send request'})).toHaveCount(0);
 await expect(page.getByRole('link',{name:'Sign in to choose delivery'})).toBeVisible();
 await expect(page.locator('#service-delivery')).toHaveCount(0);
 expect(privateReads).toBe(0);
});

for(const theme of ['light','dark'] as const){
 test('Explore contains long campus and search at 320px in '+theme,async({page})=>{
  await page.setViewportSize({width:320,height:800});
  await page.emulateMedia({colorScheme:theme});
  await fixtures(page,false);
  await page.route('**/api/v1/campuses/',r=>r.fulfill({json:{results:[{...campus,name:'University of Applied Sciences and Interdisciplinary Studies, North Campus Extension'}],next:null}}));
  await page.goto('/store');
  await page.getByRole('combobox',{name:'Campus',exact:true}).selectOption('test');
  await page.getByRole('textbox',{name:'Search',exact:true}).fill('Rice');
  await expect(page.getByRole('button',{name:'Clear search'})).toBeVisible();
  await expect(page.getByRole('button',{name:'Add Rice to cart'})).toBeVisible();
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  const search=await page.locator('.commerce-search').boundingBox();
  expect(search).not.toBeNull(); expect(search!.x+search!.width).toBeLessThanOrEqual(320);
  const caption=await page.locator('.market-photo-wrap .shop-photo-empty span').first().boundingBox(),add=await page.getByRole('button',{name:'Add Rice to cart'}).boundingBox();
  expect(caption).not.toBeNull();expect(add).not.toBeNull();expect(add!.y-(caption!.y+caption!.height)).toBeGreaterThanOrEqual(4);
 });
 test('Explore aligns prices for uneven names at 428px in '+theme,async({page})=>{
  await page.setViewportSize({width:428,height:900});
  await page.emulateMedia({colorScheme:theme});
  await fixtures(page,false);
  await page.route('**/api/v1/campuses/test/products/?*',r=>r.fulfill({json:{results:[meal,{...meal,id:2,name:'Jollof rice and grilled chicken',merchant_name:'The Campus Kitchen (Synthetic)',featured:true}],count:2,next:null}}));
  await page.goto('/store');
  await page.getByRole('combobox',{name:'Campus',exact:true}).selectOption('test');
  const prices=page.locator('.commerce-product-grid .commerce-product-price strong');
  await expect(prices).toHaveCount(2);
  await expect.poll(async()=>{const a=await prices.nth(0).boundingBox(),b=await prices.nth(1).boundingBox();return a&&b?Math.abs(a.y-b.y):999}).toBeLessThanOrEqual(2);
 });
}

for(const theme of ['light','dark'] as const){
 test('Services selectors do not tile and gift action follows fields in '+theme,async({page})=>{
  await page.setViewportSize({width:428,height:926});
  await page.emulateMedia({colorScheme:theme});
  await fixtures(page,true,['customer']);
  await page.route('**/api/v1/campuses/test/bundles/?*',r=>r.fulfill({json:{results:[{id:1,version:1,name:'Study Care',kind:'care',description:'Study pack',total_kobo:15000,available:true,items:[{name:'Notebook',quantity:1}]}],next:null}}));
  await page.route('**/api/v1/campuses/test/extended-policy/',r=>r.fulfill({json:{enabled:true,allowed_contents:'Books',instructions:'Review only',can_manage:false,merchants:[]}}));
  await page.route('**/api/v1/campuses/test/collection-points/',r=>r.fulfill({json:{results:[{id:1,name:'Gate'}]}}));
  await page.route('**/api/v1/campuses/test/tariffs/',r=>r.fulfill({json:{results:[{mode:'saver',fee_kobo:2000}]}}));
  await page.route('**/api/v1/service-requests/**',r=>r.fulfill({json:{results:[],next:null}}));
  await page.route('**/api/v1/gifts/**',r=>r.fulfill({json:{results:[]}}));
  await page.goto('/services');
  await expect(page.getByText('Study Care',{exact:true})).toBeVisible();
  await page.getByText('Delivery options',{exact:true}).click();
  for(const selector of ['#services-campus','#service-delivery','#services-collection','.service-pack-options select']){
   const style=await page.locator(selector).evaluate(e=>{const s=getComputedStyle(e);return {repeat:s.backgroundRepeat,size:s.backgroundSize,image:s.backgroundImage,position:s.backgroundPosition}});
   expect(style.repeat).toBe('no-repeat');expect(style.size).toMatch(/^16px(?: auto)?$/);expect(style.image).toContain('svg');expect(style.position).toMatch(/^(?:right 12px|calc\(100% - 12px\)) (?:center|50%)$/);
  }
  await page.getByText('Send a gift',{exact:true}).click();
  const giftStyle=await page.getByLabel('Gift bundle').evaluate(e=>{const s=getComputedStyle(e);return {repeat:s.backgroundRepeat,size:s.backgroundSize,image:s.backgroundImage,position:s.backgroundPosition}});
  expect(giftStyle.repeat).toBe('no-repeat');expect(giftStyle.size).toMatch(/^16px(?: auto)?$/);expect(giftStyle.image).toContain('svg');expect(giftStyle.position).toMatch(/^(?:right 12px|calc\(100% - 12px\)) (?:center|50%)$/);
  await page.getByLabel('Gift bundle').selectOption('1');
  const action=page.getByRole('button',{name:'Send gift invitation'});
  await expect(action).toBeDisabled();
  await page.getByLabel('Recipient username').fill('recipient');
  await expect(action).toBeEnabled();
  const message=await page.getByLabel('Gift message (optional)').boundingBox(),button=await action.boundingBox();
  expect(button!.y).toBeGreaterThan(message!.y+message!.height);
  await expect(page.getByText(/Parcel intake:/)).toHaveCount(0);
  await page.getByRole('button',{name:'Parcel enquiry'}).click();
  await expect(page.getByText(/Parcel intake:/)).toBeVisible();
  await page.getByRole('button',{name:'Find an item'}).click();
  await page.getByLabel('What do you need?').fill('Notebook');
  await expect(page.getByRole('button',{name:'Send request'})).toBeEnabled();
 });
}
