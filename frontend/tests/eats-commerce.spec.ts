import {test,expect,type Page} from '@playwright/test';
const campus={id:1,name:'Synthetic campus',slug:'test'};
const products=[{id:1,name:'Test jollof',description:'Synthetic Nigerian meal listing',category:'eats',merchant:1,merchant_name:'Synthetic kitchen',price_kobo:125050,image:'/brand/campaign/eats-960.svg',featured:false,available:true},{id:2,name:'Test snack',description:'Synthetic second seller',category:'eats',merchant:2,merchant_name:'Other test seller',price_kobo:90000,image:null,featured:false,available:true}];
async function api(page:Page,authenticated=true){await page.route('**/api/v1/**',async r=>{const req=r.request(),url=new URL(req.url()),path=url.pathname;if(path==='/api/v1/session/'){if(req.method()==='POST')authenticated=true;if(req.method()==='DELETE')authenticated=false;return r.fulfill({json:{authenticated,username:authenticated?'Test buyer':null,csrf:'test-token'}})}if(path==='/api/v1/campuses/')return r.fulfill({json:{results:[campus],next:null}});if(path==='/api/v1/campuses/test/')return r.fulfill({json:campus});if(path.endsWith('/collection-points/'))return r.fulfill({json:{enabled:true,results:[{id:1,name:'Test gate'}]}});if(path.endsWith('/tariffs/'))return r.fulfill({json:{results:[{mode:'saver',fee_kobo:10000}]}});if(/products\/\d+\/$/.test(path)){const p=products.find(x=>x.id===Number(path.split('/').at(-2)));return r.fulfill({status:p?200:404,json:p||{}})}if(path.endsWith('/products/')){const rows=products.filter(p=>(!url.searchParams.get('merchant')||String(p.merchant)===url.searchParams.get('merchant'))&&(!url.searchParams.get('q')||p.name.toLowerCase().includes(url.searchParams.get('q')!.toLowerCase())));return r.fulfill({json:{results:rows,count:rows.length,next:null}})}if(/merchants\/\d+\/$/.test(path))return r.fulfill({json:{id:1,name:'Synthetic kitchen',campus:1,featured:false}});if(path.endsWith('/merchants/'))return r.fulfill({json:{results:[{id:1,name:'Synthetic kitchen',campus:1,featured:false}],next:null}});return r.fulfill({json:{results:[],next:null}})});}
for(const width of [390,768,1024,1440,1920])test('Eats and product detail responsive '+width,async({page})=>{await api(page);await page.setViewportSize({width,height:900});await page.goto('/eats');await expect(page.getByRole('heading',{name:'Test jollof',exact:true})).toBeVisible();await page.evaluate(()=>document.fonts.ready);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();await page.screenshot({path:`test-results/eats-${width}.png`,fullPage:width===390||width===1440});await page.getByRole('heading',{name:'Test jollof',exact:true}).getByRole('link').click();await expect(page.getByRole('heading',{level:1})).toHaveText('Test jollof');await expect(page.locator('.commerce-detail-price')).toContainText('1,250.50');expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();await page.screenshot({path:`test-results/product-${width}.png`,fullPage:width===390||width===1440});});
test('cart persists across product/storefront routes and rejects another merchant',async({page})=>{await api(page);await page.goto('/eats');await page.getByRole('button',{name:'Add Test jollof to cart',exact:true}).click();await page.getByRole('heading',{name:'Test jollof',exact:true}).getByRole('link').click();await page.getByRole('link',{name:'Synthetic kitchen',exact:true}).click();await expect(page.getByRole('heading',{level:1})).toHaveText('Synthetic kitchen');await expect(page.getByLabel('Campus',{exact:true})).toBeDisabled();await expect(page.locator('.commerce-cart-summary')).toContainText('1 in your cart');await page.getByRole('button',{name:'Add Test jollof to cart',exact:true}).click();await page.getByRole('link',{name:/View cart/}).first().click();await expect(page.getByLabel('Quantity of Test jollof')).toHaveText('2');await page.getByRole('link',{name:'Eats',exact:true}).first().click();await page.getByRole('button',{name:'Add Test snack to cart',exact:true}).click();await expect(page.locator('.commerce-cart-summary')).toContainText('Complete or clear');await page.getByText('Review checkout without leaving the catalogue',{exact:true}).click();const lines=page.locator('#cart .commerce-cart-lines');await expect(lines).toContainText('Test jollof');await expect(lines).not.toContainText('Test snack');});
test('cart retries preserve delivery and idempotency after navigation',async({page})=>{await api(page);let key='',attempts=0;await page.route('**/api/v1/orders/',r=>{const data=r.request().postDataJSON();expect(data.lines).toEqual([{product:1,quantity:1}]);expect(data.delivery).toEqual({mode:'saver',point:1,expected_fee_kobo:10000});attempts++;if(attempts===1){key=data.idempotency_key;return r.fulfill({status:503,json:{detail:'Retry this reservation'}})}expect(data.idempotency_key).toBe(key);return r.fulfill({status:201,json:{id:'11111111-1111-4111-8111-111111111111',total_kobo:135050}})});await page.goto('/eats');await page.getByRole('button',{name:'Add Test jollof to cart'}).click();await page.getByRole('link',{name:/View cart/}).first().click();await page.getByRole('button',{name:/saver delivery/i}).click();await page.getByRole('button',{name:'Reserve order'}).click();await expect(page.locator('#cart').getByRole('alert')).toContainText('Retry this reservation');await page.getByRole('link',{name:'Eats',exact:true}).first().click();await page.locator('.commerce-cart-summary a').click();await page.getByRole('button',{name:'Reserve order'}).click();await expect(page.locator('.commerce-reserved')).toContainText('1,350.50');expect(attempts).toBe(2);});
test('anonymous basket survives account sign-in and sign-out clears it',async({page})=>{await api(page,false);await page.goto('/eats');await page.getByRole('button',{name:'Add Test jollof to cart'}).click();await page.locator('.commerce-cart-summary a').click();await page.getByRole('link',{name:'Sign in to reserve'}).click();await page.getByLabel('Username',{exact:true}).fill('Test buyer');await page.getByLabel('Password',{exact:true}).fill('test-only');await page.getByRole('button',{name:'Sign in',exact:true}).click();await expect(page).toHaveURL(/\/cart$/);await expect(page.locator('.commerce-cart-lines')).toContainText('Test jollof');await page.getByRole('link',{name:'Account',exact:true}).first().click();await page.getByRole('button',{name:'Sign out'}).click();await page.goto('/cart');await expect(page.locator('.commerce-empty')).toContainText('Your cart is empty');});
test('sold-out products cannot be added and hidden details recover safely',async({page})=>{await api(page);await page.route('**/api/v1/campuses/test/products/1/',r=>r.fulfill({json:{...products[0],available:false}}));await page.goto('/products/test/1');await expect(page.getByText('Currently unavailable',{exact:true})).toBeVisible();await expect(page.getByRole('button',{name:/Add to cart/})).toBeDisabled();await page.route('**/api/v1/campuses/test/products/1/',r=>r.fulfill({status:404,json:{}}));await page.getByRole('link',{name:'Eats',exact:true}).first().click();await page.goto('/products/test/1');await expect(page.getByRole('heading',{level:1})).toContainText('unavailable');await expect(page.getByRole('button',{name:/Add to cart/})).toHaveCount(0);});

test('account changes between the screen and reservation cannot submit another account’s cart',async({page})=>{await api(page);let posted=0;await page.route('**/api/v1/orders/',r=>{posted++;return r.fulfill({status:500,json:{}})});await page.goto('/eats');await page.getByRole('button',{name:'Add Test jollof to cart'}).click();await page.locator('.commerce-cart-summary a').click();await expect(page.getByRole('button',{name:'Reserve order'})).toBeEnabled();await page.route('**/api/v1/session/',r=>r.fulfill({json:{authenticated:true,username:'Another buyer',csrf:'changed'}}));await page.getByRole('button',{name:'Reserve order'}).click();await expect(page.locator('#cart').getByRole('alert')).toContainText('Your account changed');expect(posted).toBe(0);});
test('unavailable delivery information blocks reservation until a successful retry', async ({page}) => {
  await api(page);
  let failed = true;
  let successfulAttempts = 0;
  await page.route('**/api/v1/campuses/test/tariffs/', r => {
    if (failed) return r.fulfill({status:503,json:{}});
    successfulAttempts++;
    return r.fulfill({json:{results:[{mode:'saver',fee_kobo:10000}]}});
  });
  await page.goto('/eats');
  await page.getByRole('button',{name:'Add Test jollof to cart'}).click();
  await page.locator('.commerce-cart-summary a').click();
  await expect(page).toHaveURL(/\/cart$/);
  // Eats also offers an inline checkout. Wait for the destination checkout,
  // not the matching controls that can still be visible during navigation.
  const checkout = page.locator('main.commerce-cart-page');
  const reserve = checkout.getByRole('button',{name:'Reserve order'});
  const retry = checkout.getByRole('button',{name:'Retry delivery information'});
  await expect(reserve).toBeDisabled();
  await expect(retry).toBeVisible();
  expect(successfulAttempts).toBe(0);
  failed = false;
  await retry.click();
  await expect(reserve).toBeEnabled();
  expect(successfulAttempts).toBe(1);
});
for(const width of [390,768,1024,1440,1920])test('storefront and cart responsive '+width,async({page})=>{await api(page);await page.setViewportSize({width,height:900});await page.goto('/eats');await page.getByRole('button',{name:'Add Test jollof to cart'}).click();await page.getByRole('heading',{name:'Test jollof',exact:true}).getByRole('link').click();await page.getByRole('link',{name:'Synthetic kitchen',exact:true}).click();await expect(page.getByRole('heading',{level:1})).toHaveText('Synthetic kitchen');await expect(page.locator('.commerce-product-grid').getByRole('heading',{name:'Test jollof',exact:true})).toBeVisible();expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();await page.screenshot({path:`test-results/storefront-${width}.png`,fullPage:width===390||width===1440});await page.locator('.commerce-cart-summary a').click();await expect(page.getByRole('button',{name:'Reserve order'})).toBeEnabled();expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();await page.screenshot({path:`test-results/cart-${width}.png`,fullPage:width===390||width===1440});});

test('guest drawer opens the dedicated Care collection and retains campus',async({page})=>{await api(page);await page.route('**/api/v1/session/',r=>r.fulfill({json:{authenticated:false,csrf:'synthetic'}}));await page.setViewportSize({width:390,height:844});await page.goto('/store?category=eats&campus=test');await expect(page.getByRole('button',{name:'Eats',exact:true})).toHaveAttribute('aria-pressed','true');await page.getByRole('button',{name:'Open navigation'}).click();await page.getByRole('navigation',{name:'Mobile navigation'}).getByRole('link',{name:'Care',exact:true}).click();await expect(page).toHaveURL(/\/care$/);await expect(page.getByRole('heading',{name:'Nestly Care',exact:true})).toBeVisible();await expect(page.getByRole('button',{name:'All',exact:true})).toHaveAttribute('aria-pressed','true');await expect(page.getByRole('button',{name:'Eats',exact:true})).toHaveCount(0);await expect(page.getByLabel('Campus',{exact:true})).toHaveValue('test');});

test('product purchase previews the API price, resets after adding and keeps accessible mobile tabs',async({page})=>{
 await api(page);
 await page.setViewportSize({width:390,height:844});
 await page.goto('/products/test/1');
 const purchase=page.getByRole('button',{name:/Add to cart/});
 const quantity=page.getByRole('group',{name:'Product quantity'});
 await expect(quantity.getByRole('button',{name:'Decrease quantity'})).toBeDisabled();
 await quantity.getByRole('button',{name:'Increase quantity'}).click();
 await expect(quantity.getByLabel('Quantity',{exact:true})).toHaveText('2');
 await expect(purchase).toContainText('₦2,501');
 await purchase.click();
 await expect(quantity.getByLabel('Quantity',{exact:true})).toHaveText('1');
 await expect(page.getByRole('link',{name:'Shopping cart, 2 items'})).toBeVisible();
 const tabs=page.getByRole('navigation',{name:'Student navigation'});
 await expect(tabs.getByRole('link',{name:'Eats',exact:true})).toHaveAttribute('href','/eats');
 expect((await tabs.getByRole('link',{name:'Eats',exact:true}).boundingBox())!.height).toBeGreaterThanOrEqual(44);
 await page.getByRole('link',{name:'Shopping cart, 2 items'}).click();
 await expect(page.getByLabel('Quantity of Test jollof')).toHaveText('2');
});

test('long product description keeps purchase in reach while scrolling',async({page})=>{
 await api(page);
 await page.route('**/api/v1/campuses/test/products/1/',r=>r.fulfill({json:{...products[0],description:('Ingredients and serving notes for a long meal description. ').repeat(55)}}));
 await page.setViewportSize({width:390,height:844});
 await page.goto('/products/test/1');
 const action=page.getByRole('button',{name:/Add to cart/});
 await expect(action).toBeInViewport();
 await page.evaluate(()=>window.scrollTo(0,600));
 await expect(action).toBeInViewport();
 const box=await action.boundingBox();
 expect(box!.y).toBeGreaterThanOrEqual(56);
 await action.focus();
 await expect(action).toBeFocused();
});

test('a multi-item mobile cart links to fulfilment and confirms actual reservation lines',async({page})=>{
 await api(page);
 const basket=Array.from({length:6},(_,n)=>({...products[0],id:n+10,name:'Test meal '+(n+1)}));
 await page.route('**/api/v1/campuses/test/products/?**',r=>r.fulfill({json:{results:basket,count:basket.length,next:null}}));
 await page.route('**/api/v1/orders/',r=>{
  const body=r.request().postDataJSON();
  expect(body.delivery).toMatchObject({mode:'saver',point:1,expected_fee_kobo:10000});
  expect(body.lines).toHaveLength(6);
  return r.fulfill({status:201,json:{id:'11111111-1111-4111-8111-111111111111',total_kobo:760300,
    lines:basket.map(p=>({product_id:p.id,name:p.name,quantity:1,unit_kobo:p.price_kobo}))}});
 });
 await page.setViewportSize({width:390,height:844});
 await page.goto('/eats');
 for(const product of basket) await page.getByRole('button',{name:'Add '+product.name+' to cart',exact:true}).click();
 await page.locator('.commerce-cart-summary a').click();
 const shortcut=page.getByRole('link',{name:'Go to checkout'});
 await expect(shortcut).toBeVisible();
 await shortcut.focus();
 await page.keyboard.press('Enter');
 await expect(page).toHaveURL(/cart#cart-fulfilment$/);
 const group=page.getByRole('group',{name:'Fulfilment option'});
 await expect(group.getByRole('button',{name:'Reserve without delivery'})).toHaveAttribute('aria-pressed','true');
 const delivery=group.getByRole('button',{name:/Saver delivery/});
 await delivery.click();
 await expect(delivery).toHaveAttribute('aria-pressed','true');
 await page.getByRole('button',{name:'Reserve order',exact:true}).click();
 await expect(page.locator('.commerce-reserved')).toContainText('Test meal 1 + 5 more');
 await expect(page.locator('.commerce-reserved')).toContainText('No payment has been taken');
 await expect(page.locator('.commerce-reserved')).toContainText('Order 11111111');
 await expect(page.locator('.commerce-message')).toHaveCount(0);
 await expect(page.getByRole('link',{name:'View your order'})).toHaveAttribute('href','/orders?order=11111111-1111-4111-8111-111111111111');
 for(const theme of ['light','dark']){
  await page.evaluate(theme=>document.documentElement.dataset.theme=theme,theme);
  const contrast=await page.getByRole('link',{name:'View your order'}).evaluate(el=>{
   const style=getComputedStyle(el);
   function lum(rgb:string){
    const values=rgb.match(/[\d.]+/g)!.slice(0,3).map(v=>Number(v)/255);
    return values.reduce((sum,value,i)=>sum+[.2126,.7152,.0722][i]*(value<=.04045?value/12.92:((value+.055)/1.055)**2.4),0);
   }
   const a=lum(style.color),b=lum(style.backgroundColor);
   return (Math.max(a,b)+.05)/(Math.min(a,b)+.05);
  });
  expect(contrast,'Confirmation action text contrast in '+theme).toBeGreaterThanOrEqual(4.5);
 }
});

for (const missing of [true,false]) test('cart reuses the Eats fallback icon for '+(missing?'missing':'failed')+' media',async({page})=>{
 await api(page);
 if (!missing) {
  await page.route('**/api/v1/campuses/test/products/**', r=>r.fulfill({json:{
   results:[{...products[1],image:'/preview-deliberately-missing.jpg'}],count:1,next:null,
  }}));
  await page.route('**/preview-deliberately-missing.jpg', r=>r.fulfill({status:404,body:''}));
 }
 await page.goto('/eats');
 const add=page.getByRole('button',{name:'Add Test snack to cart',exact:true});
 await expect(add).toBeVisible();
 await add.click();
 await page.locator('.commerce-cart-summary a').first().click();
 const fallback=page.locator('main.commerce-cart-page .commerce-cart-lines .shop-photo-empty');
 await expect(fallback).toHaveText(missing?'No photo yet':'Photo unavailable');
 await expect(fallback.locator('svg')).toHaveAttribute('aria-hidden','true');
 await expect(fallback.locator('svg path').first()).toHaveAttribute('d',/^M4 3v7/);
});

test('slow product image keeps the catalogue card geometry stable',async({page})=>{
 await api(page);
 const url='**/brand/campaign/eats-960.svg';
 let resume!:()=>void;
 const delayed=new Promise<void>(resolve=>{resume=resolve;});
 await page.route(url,async route=>{await delayed;await route.continue();});
 await page.goto('/eats',{waitUntil:'domcontentloaded'});
 const tile=page.locator('.commerce-product').filter({has:page.getByRole('heading',{name:'Test jollof',exact:true})});
 const img=tile.getByRole('img',{name:'Test jollof',exact:true});
 const wrap=tile.locator('.market-photo-wrap');
 try {
  await img.scrollIntoViewIfNeeded();
  await expect(img).toBeVisible();
  expect(await img.evaluate((im:HTMLImageElement)=>im.naturalWidth)).toBe(0);
  const before=await wrap.boundingBox();
  expect(before).not.toBeNull();
  resume();
  await expect.poll(()=>img.evaluate((im:HTMLImageElement)=>im.naturalWidth)).toBeGreaterThan(0);
  const after=await wrap.boundingBox();
  expect(after).not.toBeNull();
  expect(after!.height).toBeCloseTo(before!.height,0);
  expect(after!.width).toBeCloseTo(before!.width,0);
 } finally { resume(); }
});
