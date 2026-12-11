import {test,expect} from '@playwright/test';
test('installed guest can skip onboarding, browse, and retain completion on reload',async({page})=>{
 await page.addInitScript(()=>Object.defineProperty(navigator,'standalone',{configurable:true,value:true}));
 await page.route('**/api/v1/**',route=>route.fulfill({json:route.request().url().includes('/session/')?{authenticated:false,csrf:'synthetic'}:{results:[],next:null}}));
 await page.setViewportSize({width:390,height:844});
 await page.goto('/');
 await expect(page).toHaveURL(/\/home$/);
 await expect(page.getByRole('dialog')).toBeVisible();
 await page.getByRole('button',{name:'Skip',exact:true}).click();
 await expect(page.getByRole('dialog')).toHaveCount(0);
 await expect(page.locator('.student-welcome h1')).toContainText('Welcome to Nestly');
 await expect(page.getByRole('navigation',{name:'Student navigation'})).toBeVisible();
 await expect(page.locator('.nestly-launch-splash')).toBeHidden();
 await page.reload();
 await expect(page.locator('.student-welcome h1')).toContainText('Welcome to Nestly');
 await expect(page.getByRole('dialog')).toHaveCount(0);
});
test('installed deep link is not replaced by onboarding or home',async({page})=>{
 await page.addInitScript(()=>Object.defineProperty(navigator,'standalone',{configurable:true,value:true}));
 await page.route('**/api/v1/**',route=>route.fulfill({json:route.request().url().includes('/session/')?{authenticated:false,csrf:'synthetic'}:{results:[],next:null}}));
 await page.goto('/store?category=care');
 await expect(page).toHaveURL(/\/store\?category=care$/);
 await expect(page.getByRole('dialog')).toHaveCount(0);
});

test('installed onboarding and guest home work while the session request is pending',async({page})=>{
 await page.addInitScript(()=>Object.defineProperty(navigator,'standalone',{configurable:true,value:true}));
 let finish!:()=>void;const pending=new Promise<void>(r=>{finish=r});
 let privateCalls=0;
 await page.route('**/api/v1/**',async route=>{
  const path=new URL(route.request().url()).pathname;
  if(path==='/api/v1/session/'){await pending;await route.fulfill({json:{authenticated:false,csrf:'synthetic'}}).catch(()=>{});return;}
  if(path.startsWith('/api/v1/orders/'))privateCalls++;
  await route.fulfill({json:{results:[],next:null}});
 });
 try{
  await page.goto('/',{waitUntil:'domcontentloaded'});
  await expect(page).toHaveURL(/\/home$/,{timeout:4000});
  await page.getByRole('button',{name:'Skip',exact:true}).click();
  await expect(page.locator('.student-welcome h1')).toContainText('Welcome to Nestly');
  await expect(page.locator('.nestly-launch-splash')).toBeHidden();
  expect(privateCalls).toBe(0);
 }finally{finish()}
});

test('a rejected native installation prompt falls back to useful instructions',async({page})=>{
 await page.route('**/api/v1/**',route=>route.fulfill({json:{authenticated:false,csrf:'synthetic',results:[]}}));
 await page.goto('/');
 const install=page.getByRole('button',{name:'Add Nestly to your phone'});
 await expect(install).toBeVisible();
 await page.evaluate(()=>{const event=new Event('beforeinstallprompt',{cancelable:true});Object.assign(event,{prompt:()=>Promise.reject(new Error('Install prompt unavailable')),userChoice:Promise.resolve({outcome:'dismissed'})});window.dispatchEvent(event)});
 await install.click();
 await expect(page.locator('#nestly-install')).toContainText(/Open your browser menu|In Safari, tap Share/);
});
