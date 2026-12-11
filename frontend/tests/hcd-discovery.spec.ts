import {test,expect} from '@playwright/test';

// Explicitly mocked catalogue fixture only; the installed suite still exercises the real worker.
test.use({serviceWorkers:'block'});

for(const width of [320,430,768,1440])for(const theme of ['light','dark']){
 test('Eats first and tagged navigation at '+width+' in '+theme,async({page})=>{
  await page.setViewportSize({width,height:900});
  await page.addInitScript(theme=>localStorage.setItem('nestly-theme',theme),theme);
  await page.route('**/api/v1/**',route=>{
   const p=new URL(route.request().url()).pathname;
   return route.fulfill({json:p==='/api/v1/session/'?{authenticated:false,csrf:'synthetic'}:p==='/api/v1/campuses/'?{results:[{id:1,name:'Screening campus',slug:'screening'}],next:null}:{results:[],next:null}});
  });
  await page.goto('/?campus=screening');
  const hero=page.locator('.flagship-hero');
  const primary=hero.getByRole('link',{name:'Explore Nestly Eats'});
  await expect(hero.getByLabel('Campus',{exact:true})).toHaveValue('screening');
  await expect(primary).toHaveAttribute('href','/eats?campus=screening');
  await expect(page.locator('header').getByRole('link',{name:'Shopping cart'})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  expect(await page.evaluate(()=>document.documentElement.dataset.theme)).toBe(theme);
  if(width<=800){
   const toggle=page.getByRole('button',{name:'Open navigation'});
   await toggle.click();
   const nav=page.getByRole('navigation',{name:'Mobile navigation'});
   await expect(nav.getByRole('link',{name:'Eats',exact:true})).toBeVisible();
   await page.keyboard.press('Escape');
   await expect(toggle).toBeFocused();
  }
  await primary.click();
  await expect(page).toHaveURL(/\/eats\?campus=screening$/);
  await expect(page.getByRole('heading',{name:'Nestly Eats',exact:true})).toBeVisible();
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  if(width>800)await expect(page.getByRole('navigation',{name:'Main navigation'}).getByRole('link',{name:'Eats',exact:true})).toHaveAttribute('aria-current','page');
 });
}

test('a populated cart badge fits a 320px mobile header and leads to checkout',async({page})=>{
 await page.setViewportSize({width:320,height:740});
 await page.route('**/api/v1/**',route=>{
  const p=new URL(route.request().url()).pathname;
  if(p==='/api/v1/session/')return route.fulfill({json:{authenticated:true,username:'Test student',csrf:'synthetic'}});
  if(p==='/api/v1/campuses/')return route.fulfill({json:{results:[{id:1,name:'Test campus',slug:'test'}],next:null}});
  if(p.endsWith('/products/'))return route.fulfill({json:{results:[{id:1,name:'Test lunch',category:'eats',price_kobo:120000,image:null,merchant:1,merchant_name:'Test shop',available:true,description:'Synthetic meal'}],next:null}});
  return route.fulfill({json:{results:[],next:null}});
 });
 await page.goto('/eats');
 await page.getByRole('button',{name:'Add Test lunch to cart'}).click();
 const cart=page.locator('header').getByRole('link',{name:/Shopping cart, 1 item/});
 await expect(cart).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await cart.click();
 await expect(page.getByRole('heading',{name:'Your cart',exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Reserve order'})).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
});
