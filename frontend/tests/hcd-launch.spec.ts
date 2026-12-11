import {test,expect} from '@playwright/test';
test('fast installed launch keeps the branded splash visible before onboarding',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 await page.addInitScript(()=>{
  Object.defineProperty(navigator,'standalone',{configurable:true,value:true});
  const measure={opened:0,closed:0};
  Object.assign(window,{nestlySplashMeasure:measure});
  const o=new MutationObserver(()=>{
   const on=document.documentElement?.dataset.nestlyLaunching==='true';
   if(on&&!measure.opened)measure.opened=performance.now();
   if(!on&&measure.opened&&!measure.closed)measure.closed=performance.now();
  });
  o.observe(document,{attributes:true,attributeFilter:['data-nestly-launching'],subtree:true});
 });
 await page.route('**/api/v1/**',r=>r.fulfill({json:new URL(r.request().url()).pathname==='/api/v1/session/'?{authenticated:false,csrf:'synthetic'}:{results:[],next:null}}));
 await page.goto('/',{waitUntil:'commit'});
 const splash=page.getByLabel('Opening Nestly');
 await expect(splash).toBeVisible();
 await expect(page.getByRole('dialog')).toHaveCount(0);
 await expect(splash).toBeHidden({timeout:5000});
 await expect(page.getByRole('dialog')).toBeVisible();
 const ms=await page.evaluate(()=>{const m=(window as typeof window&{nestlySplashMeasure:{opened:number;closed:number}}).nestlySplashMeasure;return m.closed-m.opened;});
 expect(ms).toBeGreaterThanOrEqual(2300);
 expect(ms).toBeLessThan(4300);
 await page.getByRole('button',{name:'Skip',exact:true}).click();
 await expect(splash).toBeHidden();
 await page.getByRole('navigation',{name:'Student navigation'}).getByRole('link',{name:'Eats',exact:true}).click();
 await expect(splash).toBeHidden();
});
