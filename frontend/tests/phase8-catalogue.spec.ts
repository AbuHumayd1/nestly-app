import {expect,test} from '@playwright/test';
// This catalogue test uses mocked responses; PWA tests keep the real worker enabled.
test.use({serviceWorkers:"block"});
const campus={id:1,name:'Campus for catalogue acceptance',slug:'test'};
const make=(category:'eats'|'care',image:string)=>Array.from({length:8},(_,i)=>({
 id:i+(category==='eats'?1:100),name:i===1?'An intentionally longer '+category+' title at narrow widths':category+' listing '+i,
 category,merchant:1,merchant_name:'Campus seller',featured:i%2===0,price_kobo:125000,
 image,available:true,description:'',
}));
for(const theme of ['light','dark']){
 for(const width of [320,1440]){
  test(`Phase 8 catalogue density and safe photo fit: ${theme} ${width}`,async({page})=>{
   await page.setViewportSize({width,height:860});
   await page.addInitScript(t=>localStorage.setItem('nestly-theme',t),theme);
   await page.route('**/api/v1/**',route=>{
    const url=new URL(route.request().url());
    const response=url.pathname.endsWith('/session/')?{authenticated:false}:url.pathname.endsWith('/campuses/')?{results:[campus],next:null}:url.pathname.endsWith('/products/')?{results:url.searchParams.get('domain')==='eats'?make('eats','/brand/campaign/eats-384.svg'):make('care','/brand/campaign/care-384.svg'),next:null,count:8}:{results:[],next:null};
    return route.fulfill({json:response});
   });
   for(const domain of ['eats','care']){
    await page.goto('/'+domain+'?campus=test');
    await expect(page.locator('html')).toHaveAttribute('data-theme',theme);
    const cards=page.locator('.commerce-product-grid .commerce-product');
    await expect(cards).toHaveCount(8);
    await expect(page.locator(`.commerce-product:not([data-category="${domain}"])`)).toHaveCount(0);
    const photo=cards.first().locator('img.shop-product-photo');
    await expect.poll(()=>photo.evaluate((im:HTMLImageElement)=>im.naturalWidth>0)).toBe(true);
    await expect(photo).toHaveCSS('object-fit',domain==='care'?'contain':'cover');
    expect(await page.locator('.commerce-product-grid').evaluate(el=>getComputedStyle(el).gridTemplateColumns.split(' ').length)).toBe(width===320?2:4);
    const actions=cards.first().getByRole('button',{name:/Add /});
    expect((await actions.boundingBox())!.height).toBeGreaterThanOrEqual(44);
    await actions.focus();await expect(actions).toBeFocused();
    const a=(await cards.nth(0).locator('.commerce-product-price strong').boundingBox())!;
    const b=(await cards.nth(1).locator('.commerce-product-price strong').boundingBox())!;
    expect(Math.abs(a.y-b.y)).toBeLessThanOrEqual(2);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
   }
  });
 }
}

const longProductName='Fried Rice, Goat Meat & Coleslaw with a Side of Fried Plantain';
for(const theme of ['light','dark']){
 test(`Phase 8 product detail hierarchy and distinct tabs: ${theme}`,async({page})=>{
  await page.setViewportSize({width:320,height:860});
  await page.addInitScript(t=>localStorage.setItem('nestly-theme',t),theme);
  const product={...make('eats','/brand/campaign/eats-384.svg')[0],name:longProductName};
  await page.route('**/api/v1/**',route=>{
   const path=new URL(route.request().url()).pathname;
   const response=path.endsWith('/session/')?{authenticated:true,username:'catalogue-student',roles:['student'],csrf:'test'}:path.endsWith('/campuses/')?{results:[campus],next:null}:path.endsWith('/products/1/')?product:{results:[],next:null,count:0};
   return route.fulfill({json:response});
  });
  await page.goto('/products/test/1?domain=eats');
  await expect(page.locator('html')).toHaveAttribute('data-theme',theme);
  const title=page.getByRole('heading',{level:1,name:longProductName});
  await expect(title).toBeVisible();
  const fontSize=()=>title.evaluate(el=>Number.parseFloat(getComputedStyle(el).fontSize));
  expect(await fontSize()).toBeGreaterThanOrEqual(21);
  expect(await fontSize()).toBeLessThanOrEqual(24);
  const purchase=page.getByRole('button',{name:/Add to cart/});
  await expect(purchase).toBeEnabled();
  expect((await purchase.boundingBox())!.height).toBeGreaterThanOrEqual(44);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  const tabs=page.getByRole('navigation',{name:'Student navigation'});
  const care=tabs.getByRole('link',{name:'Care'}),orders=tabs.getByRole('link',{name:'Orders'});
  await expect(tabs).toBeVisible();
  await expect(care).toHaveAttribute('href','/care');
  await expect(orders).toHaveAttribute('href','/orders');
  await expect(care.locator('svg path')).toHaveCount(1);
  await expect(orders.locator('svg rect')).toHaveCount(1);
  await expect(care.locator('svg')).toHaveAttribute('aria-hidden','true');
  await expect(orders.locator('svg')).toHaveAttribute('aria-hidden','true');
  await page.setViewportSize({width:1440,height:900});
  expect(await fontSize()).toBeGreaterThanOrEqual(32);
 });
}

test('Phase 8 reviewed photo framing stays scoped to known assets, not product type',async({page})=>{
 const image='<svg xmlns="http://www.w3.org/2000/svg" width="500" height="800"><rect width="500" height="800" fill="tan"/></svg>';
 await page.setViewportSize({width:390,height:844});
 const prefix='/media/products/nestly-phase8-demo-v1/';
 await page.route('**'+prefix+'**',route=>route.fulfill({body:image,contentType:'image/svg+xml'}));
 await page.route('**/api/v1/**',route=>{
  const url=new URL(route.request().url());
  const eats=url.searchParams.get('domain')==='eats';
  const filenames=eats?['fried-rice-goat-coleslaw.jpg','beef-suya.jpg','zobo.jpg']:['toothbrush.jpg','african-black-soap.jpg','water-bottle.jpg'];
  const data=make(eats?'eats':'care','').slice(0,3).map((p,i)=>({...p,image:prefix+filenames[i].replace('.jpg','-'+'a'.repeat(20)+'.jpg')}));
  return route.fulfill({json:url.pathname.endsWith('/session/')?{authenticated:false}:url.pathname.endsWith('/campuses/')?{results:[campus],next:null}:url.pathname.endsWith('/products/')?{results:data,next:null,count:3}:{results:[],next:null}});
 });
 for(const theme of ['light','dark']){
  await page.goto('/account');
  await page.evaluate(t=>localStorage.setItem('nestly-theme',t),theme);
  for(const domain of ['eats','care']){
   await page.goto('/'+domain+'?campus=test');
   await expect(page.locator('html')).toHaveAttribute('data-theme',theme);
   const photos=page.locator('.commerce-product-grid img.shop-product-photo');
   await expect(photos).toHaveCount(3);
   for(const photo of await photos.all()) await expect.poll(()=>photo.evaluate((im:HTMLImageElement)=>im.naturalWidth>0)).toBe(true);
   await expect(photos.nth(0)).toHaveCSS('object-position',domain==='eats'?'50% 70%':'50% 100%');
   await expect(photos.nth(0)).toHaveCSS('object-fit','cover');
   await expect(photos.nth(1)).toHaveCSS('object-fit','cover');
   await expect(photos.nth(2)).toHaveCSS('object-fit',domain==='eats'?'cover':'contain');
   await expect(photos.nth(2)).not.toHaveAttribute('data-photo-framing',/./);
  }
 }
});
