import { expect, test } from '@playwright/test';

test('Nestly Eats puts catalogue photography and a usable add control in the first mobile viewport', async ({page}) => {
  await page.setViewportSize({width:390,height:844});
  await page.route('**/api/v1/**', async route => {
    const url=new URL(route.request().url());
    if(url.pathname==='/api/v1/session/') return route.fulfill({json:{authenticated:false,csrf:'test-only'}});
    if(url.pathname==='/api/v1/campuses/') return route.fulfill({json:{results:[{id:1,slug:'test',name:'Test campus'}],next:null}});
    if(url.pathname.includes('/products/')) return route.fulfill({json:{results:[
      {id:1,name:'Test rice bowl',merchant:1,merchant_name:'Test kitchen',category:'eats',price_kobo:125000,image:'/brand/campaign/eats-384.svg',available:true},
      {id:2,name:'Test sold out dish',merchant:1,merchant_name:'Test kitchen',category:'eats',price_kobo:90000,image:null,available:false}
    ],count:2,next:null}});
    return route.fulfill({json:{results:[],next:null}});
  });
  await page.goto('/eats');
  await expect(page.getByRole('heading',{name:'Nestly Eats',exact:true})).toBeVisible();
  await expect(page.getByLabel('Campus',{exact:true})).toHaveValue('test');
  await expect(page.getByRole('textbox',{name:'Search',exact:true})).toBeVisible();
  const photo=page.getByRole('img',{name:'Test rice bowl'});
  await expect(photo).toBeInViewport({ratio:0.9});
  await expect.poll(()=>photo.evaluate((el:HTMLImageElement)=>el.naturalWidth)).toBeGreaterThan(0);
  const add=page.getByRole('button',{name:'Add Test rice bowl to cart'});
  const box=await add.boundingBox();
  expect(box?.width).toBeGreaterThanOrEqual(44);
  expect(box?.height).toBeGreaterThanOrEqual(44);
  await expect(page.getByRole('button',{name:'Add Test sold out dish to cart'})).toBeDisabled();
  await add.click();
  await expect(page.locator('.commerce-cart-summary a')).toContainText('View cart');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
});
