import {test,expect} from '@playwright/test';

test('Eats filters remain in one keyboard-scrollable mobile row',async({page})=>{
 await page.setViewportSize({width:320,height:740});
 await page.route('**/api/v1/**',route=>{
  const path=new URL(route.request().url()).pathname;
  return route.fulfill({json:path==='/api/v1/session/'?{authenticated:false,csrf:'synthetic'}:path==='/api/v1/campuses/'?{results:[{id:1,name:'Test campus',slug:'test'}],next:null}:{results:[],next:null}});
 });
 await page.goto('/eats');
 const rail=page.locator('.market-meal-filters'),all=rail.getByRole('button',{name:'All meals'}),last=rail.getByRole('button',{name:'Campus Favourites'});
 await expect(last).toBeAttached();
 expect(Math.abs((await all.boundingBox())!.y-(await last.boundingBox())!.y)).toBeLessThan(2);
 expect(await rail.evaluate(el=>el.scrollWidth>el.clientWidth)).toBeTruthy();
 await last.focus();await expect(last).toBeFocused();await expect.poll(()=>rail.evaluate(el=>el.scrollLeft)).toBeGreaterThan(0);
 await page.keyboard.press('Space');await expect(last).toHaveAttribute('aria-pressed','true');
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
});
