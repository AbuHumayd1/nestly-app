import {test,expect} from '@playwright/test';
const campuses={results:[{id:1,name:'Test campus',slug:'test'},{id:2,name:'Other campus',slug:'other'}],next:null};
async function fixture(page:import('@playwright/test').Page){
 await page.route('**/api/v1/**',async route=>{
  const url=new URL(route.request().url());
  if(url.pathname==='/api/v1/campuses/')return route.fulfill({json:campuses});
  if(url.pathname.endsWith('/session/'))return route.fulfill({json:{authenticated:false,csrf:'test'}});
  if(url.pathname.endsWith('/collection-points/'))return route.fulfill({json:{enabled:false,results:[]}});
  return route.fulfill({json:{results:[],next:null}});
 });
}
for(const width of [320,390,768,1024,1440,1920]){
 test('flagship responsive '+width,async({page})=>{
  await fixture(page);
  await page.setViewportSize({width,height:width===390?844:1000});
  await page.goto('/');
  await expect(page.getByRole('heading',{level:1})).toHaveText('A little closer to home.');
  const collections=page.locator('.flagship-category');
  await expect(collections).toHaveCount(2);
  await expect(collections.filter({hasText:'Nestly Eats'})).toHaveAttribute('href',/^\/eats(?:\?|$)/);
  await expect(collections.filter({hasText:'Nestly Care'})).toHaveAttribute('href',/^\/care(?:\?|$)/);
  await expect(page.locator('.flagship-phone')).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
  await page.locator('.flagship-footer').scrollIntoViewIfNeeded();
  await expect(page.getByRole('link',{name:'Merchant workspace',exact:true})).toBeVisible();
  await expect.poll(()=>page.locator('.flagship-category img').evaluateAll((images:HTMLImageElement[])=>images.every(img=>img.naturalWidth>0))).toBeTruthy();
  await page.evaluate(()=>scrollTo(0,0));
  await page.screenshot({path:`test-results/flagship-${width}.png`,fullPage:true});
 });
}
test('campus discovery links carry the matching product, campus and storefront',async({page})=>{
 await fixture(page);
 const rice={id:1,merchant:1,merchant_name:'Test seller',name:'Test rice',description:'Test fixture',category:'eats',price_kobo:125000,image:null,available:true};
 await page.route('**/api/v1/campuses/test/products/**',route=>route.fulfill({json:new URL(route.request().url()).pathname.endsWith('/1/')?rice:{results:[rice],next:null}}));
 await page.goto('/');
 await page.getByLabel('Campus',{exact:true}).selectOption('test');
 const product=page.locator('.home-product');
 await expect(product).toContainText('Test rice');
 await expect(product).toContainText('No photo yet');
 await expect(product.locator('img')).toHaveCount(0);
 await product.click();
 await expect(page).toHaveURL(/\/products\/test\/1\?domain=eats$/);
 await expect(page.getByRole('heading',{name:'Test rice',exact:true})).toBeVisible();
 await expect(page.getByRole('link',{name:'Catalogue',exact:true})).toHaveAttribute('href','/eats?campus=test&category=eats');
});
test('campus errors recover and empty data does not invent products',async({page})=>{
 await fixture(page);let fail=true;
 await page.route(/\/api\/v1\/campuses\/(?:\?.*)?$/,route=>fail?route.fulfill({status:503,json:{}}):route.fulfill({json:campuses}));
 await page.goto('/');
 await expect(page.getByRole('search',{name:'Campus catalogue'}).locator('..').getByRole('alert')).toContainText('couldn’t load campuses');
 fail=false;await page.getByRole('button',{name:'Try again',exact:true}).click();
 await page.getByLabel('Campus',{exact:true}).selectOption('test');
 await expect(page.getByRole('heading',{name:'No products available'})).toBeVisible();
 await expect(page.locator('.home-product')).toHaveCount(0);
 await page.locator('.flagship-category[data-nestly-section="care"]').click();
 await expect(page.getByLabel('Campus',{exact:true})).toHaveValue('test');
 await expect(page).toHaveURL(/\/care\?/);
 await expect(page.getByRole('heading',{level:1})).toHaveText('Nestly Care');
});
test('installation instructions have a meaningful anchor and reduced motion is honoured',async({page})=>{
 await fixture(page);await page.emulateMedia({reducedMotion:'reduce'});await page.goto('/');
 await page.locator('.flagship-install a').click();
 await expect(page.locator('#nestly-install')).toBeInViewport();
 await page.locator('#nestly-install button').click();
 await expect(page.locator('#nestly-install')).toContainText('browser menu');
 expect(await page.locator('.flagship-category img').first().evaluate(el=>getComputedStyle(el).transitionDuration)).toBe('0s');
});

test('anonymous campus discovery explains delivery permissions without claiming unavailability',async({page})=>{
 await fixture(page);let deliveryRequests=0;await page.route('**/api/v1/campuses/test/tariffs/',r=>{deliveryRequests++;return r.fulfill({status:403,json:{}})});await page.route('**/api/v1/campuses/test/collection-points/',r=>{deliveryRequests++;return r.fulfill({status:403,json:{}})});await page.goto('/');await page.getByLabel('Campus',{exact:true}).selectOption('test');await expect(page.getByText('Sign in with your campus account to see permitted delivery and collection options.',{exact:true})).toBeVisible();expect(deliveryRequests).toBe(0);
});

test('public hero search keeps campus, encodes the query and works by keyboard',async({page})=>{
 await fixture(page);await page.setViewportSize({width:390,height:844});await page.goto('/');
 const hero=page.locator('.flagship-hero');
 await expect(page.getByLabel('Campus',{exact:true})).toHaveCount(1);
 await hero.getByLabel('Campus',{exact:true}).selectOption('other');
 const query=hero.getByRole('textbox',{name:'Search your campus'});
 await query.fill('  Rice & stew  ');await query.press('Enter');
 await expect(page.getByLabel('Campus',{exact:true})).toHaveValue('other');
 await expect(page.getByLabel('Search',{exact:true})).toHaveValue('Rice & stew');
 expect(new URL(page.url()).searchParams.get('q')).toBe('Rice & stew');
});

test('long campus names stay selectable; hero preview uses available API meals',async({page})=>{
 await fixture(page);await page.setViewportSize({width:1280,height:900});
 const campus={id:1,name:'University Campus With a Long Official Name and Multiple Teaching Sites',slug:'long-name'};
 await page.route('**/api/v1/campuses/',r=>r.fulfill({json:{results:[campus,...campuses.results],next:null}}));
 await page.route('**/api/v1/campuses/long-name/products/**',r=>r.fulfill({json:{results:[{
  id:8,merchant:1,merchant_name:'Synthetic seller',name:'API rice bowl',category:'eats',price_kobo:170000,image:null,
 }],next:null}}));
 await page.goto('/');
 const picker=page.getByRole('combobox',{name:'Campus'});
 await picker.selectOption('long-name');
 await expect(picker).toHaveAttribute('title',campus.name);
 await expect(page.locator('.phone-meal-grid')).toContainText('API rice bowl');
 await expect(page.locator('.flagship-scene-caption')).toHaveCount(0);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
 await page.getByRole('textbox',{name:'Search your campus'}).fill('Rice');
 await page.getByRole('textbox',{name:'Search your campus'}).press('Enter');
 await expect(page.getByLabel('Campus',{exact:true})).toHaveValue('long-name');
 await expect(page.getByLabel('Search',{exact:true})).toHaveValue('Rice');
});

for (const width of [320, 390, 768, 1440]) for (const theme of ['light', 'dark']) {
 test(`freestanding public hero at ${width}px in ${theme}`,async({page})=>{
  await fixture(page);
  await page.addInitScript(theme=>localStorage.setItem('nestly-theme',theme),theme);
  await page.setViewportSize({width,height:900});
  await page.goto('/');
  const heading=page.getByRole('heading',{level:1});
  await expect(heading).toHaveText('A little closer to home.');
  await expect(heading.locator('.hero-home svg')).toBeVisible();
  await expect(page.locator('html')).toHaveAttribute('data-theme',theme);
  await expect(page.getByRole('link',{name:'Explore Nestly Eats'})).toBeVisible();
  const scene=page.locator('.flagship-scene');
  await expect(scene).toHaveAttribute('aria-hidden','true');
  await expect.poll(()=>scene.locator('.flagship-props').evaluateAll(images=>images.length===2&&images.every(el=>{
   const img=el as HTMLImageElement;
   return img.naturalWidth>0 && getComputedStyle(img).borderRadius==='0px';
  }))).toBeTruthy();
  const bounds=await scene.boundingBox(),phone=await scene.locator('.flagship-phone').boundingBox();
  expect(phone!.x).toBeGreaterThan(bounds!.x);
  expect(phone!.x+phone!.width).toBeLessThan(bounds!.x+bounds!.width);
  if(width<760)expect((await page.getByRole('link',{name:'Explore Nestly Eats'}).boundingBox())!.y).toBeLessThan(bounds!.y);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(width);
 });
}
