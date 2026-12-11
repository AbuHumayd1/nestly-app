import {test,expect} from '@playwright/test';
test('shared shell desktop navigation and configurable brand',async({page})=>{
 await page.setViewportSize({width:1440,height:900});
 await page.goto('/');
 const header=page.locator('.nestly-header');
 await expect(header.getByRole('img',{name:'Nestly'})).toBeVisible();
 await expect(header.getByRole('navigation',{name:'Main navigation'})).toBeVisible();
 await expect(header.getByRole('link',{name:'Nestly Eats',exact:true})).toHaveAttribute('href','/eats');
 expect(await page.locator('html').evaluate(el=>getComputedStyle(el).getPropertyValue('--nestly-primary').trim().toUpperCase())).toBe('#321B48');
});
test('mobile menu opens, closes, navigates and does not cause horizontal overflow',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 await page.goto('/');
 const toggle=page.getByRole('button',{name:'Open navigation'});
 await expect(toggle).toBeVisible();
 await toggle.click();
 const nav=page.getByRole('navigation',{name:'Mobile navigation'});
 await expect(nav).toBeVisible();
 await page.keyboard.press('Escape');
 await expect(nav).toBeHidden();
 await toggle.click();
 await nav.getByRole('link',{name:'Eats',exact:true}).click();
 await expect(page).toHaveURL(/\/eats$/);
 await expect(nav).toBeHidden();
 await expect(page.getByRole('img',{name:'Nestly',exact:true})).toHaveCount(1);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBeTruthy();
});


test('the installed app uses one mobile navigation, with appearance in Account',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 await page.addInitScript(()=>{Object.defineProperty(navigator,'standalone',{configurable:true,value:true});localStorage.setItem('nestly-onboarding-v1','done');});
 await page.route('**/api/v1/session/',r=>r.fulfill({json:{authenticated:false,csrf:'synthetic'}}));
 await page.goto('/store');
 const nav=page.getByRole('navigation',{name:'Student navigation'});
 await expect(nav).toBeVisible();
 await expect(page.getByRole('button',{name:'Open navigation'})).toBeHidden();
 await expect(page.locator('header').getByText('Appearance',{exact:true})).toHaveCount(0);
 await nav.getByRole('link',{name:'Account',exact:true}).click();
 await expect(page.getByRole('region',{name:'Appearance'})).toBeVisible();
 await expect(page.getByRole('switch',{name:'Dark mode'})).toBeVisible();
});
