import {test,expect,type Page} from '@playwright/test';
import {join} from 'node:path';

async function mockGuest(page:Page){
 await page.route('**/api/v1/**',route=>route.fulfill({json:new URL(route.request().url()).pathname==='/api/v1/session/'?{authenticated:false,csrf:'synthetic'}:{results:[],next:null}}));
}
const iosStandalone=()=>Object.defineProperty(navigator,'standalone',{configurable:true,value:true});
async function snap(page:Page,name:string){
 if(!process.env.NESTLY_PWA_EVIDENCE)return;
 await page.evaluate(()=>document.fonts.ready);
 await page.screenshot({path:join(process.env.NESTLY_PWA_EVIDENCE,name+'.png')});
}

test('normal browser retains the flagship with install metadata and working icons',async({page,request})=>{
 await mockGuest(page);
 await page.goto('/');
 await expect(page.getByRole('heading',{level:1})).toContainText(/A little closer to home/);
 await expect(page.getByRole('dialog')).toHaveCount(0);
 await expect(page.getByLabel('Opening Nestly')).toBeHidden();
 await expect(page.getByRole('button',{name:'Add Nestly to your phone'})).toBeVisible();
 const appleIcon=await page.locator('link[rel="apple-touch-icon"]').getAttribute('href');
 expect(appleIcon).toBe('/icons/wordmark-apple.png');
 const response=await request.get('/manifest.webmanifest');
 expect(response.ok()).toBe(true);
 const manifest=await response.json();
 expect(manifest).toMatchObject({id:'/',scope:'/',start_url:'/',display:'standalone',name:'Nestly'});
 for(const icon of [...manifest.icons,{src:appleIcon,sizes:'180x180'}]){
  const r=await request.get(icon.src);
  expect(r.ok()).toBe(true);
  expect(r.headers()['content-type']).toContain('image/png');
  const bytes=await r.body();
  const [w,h]=icon.sizes.split('x').map(Number);
  expect([bytes.readUInt32BE(16),bytes.readUInt32BE(20)]).toEqual([w,h]);
 }
});

for(const theme of ['light','dark']){
 test('installed '+theme+' onboarding advances, goes back and remembers completion',async({page,browserName})=>{
  await page.setViewportSize({width:390,height:844});
  await page.addInitScript(iosStandalone);
  await page.addInitScript(value=>localStorage.setItem('nestly-theme',value),theme);
  await mockGuest(page);
  await page.goto('/');
  const dialog=page.getByRole('dialog');
  await expect(dialog).toHaveAccessibleName('A little closer to home.');
  const photo=dialog.locator('.nestly-onboarding-photo img');
  await expect.poll(()=>photo.evaluate(el=>(el as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);
  await snap(page,browserName+'-'+theme+'-01-onboarding');
  await dialog.getByRole('button',{name:'Continue'}).click();
  await expect(dialog).toHaveAccessibleName('Make room for care.');
  await dialog.getByRole('button',{name:'Back'}).click();
  await expect(dialog).toHaveAccessibleName('A little closer to home.');
  await dialog.getByRole('button',{name:'Continue'}).click();
  await expect(dialog).toHaveAccessibleName('Make room for care.');
  await dialog.getByRole('button',{name:'Continue'}).click();
  await expect(dialog).toHaveAccessibleName('Thoughtfulness travels.');
  await dialog.getByRole('button',{name:'Explore Nestly'}).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole('navigation',{name:'Student navigation'}).getByRole('link')).toHaveCount(5);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await snap(page,browserName+'-'+theme+'-02-home');
  await page.reload();
  await expect(page.locator('.student-welcome h1')).toContainText('Welcome to Nestly');
  await expect(dialog).toHaveCount(0);
 });
}

test('keyboard dismissal works and bottom navigation preserves the sign-in boundary',async({page})=>{
 await page.setViewportSize({width:320,height:540});
 await page.addInitScript(iosStandalone);
 await mockGuest(page);
 await page.goto('/home');
 const dialog=page.getByRole('dialog');
 await expect(dialog).toBeVisible();
 await page.keyboard.press('Tab');
 expect(await dialog.evaluate(d=>d.contains(document.activeElement))).toBe(true);
 await page.keyboard.press('Escape');
 await expect(dialog).toHaveCount(0);
 const nav=page.getByRole('navigation',{name:'Student navigation'});
 await nav.getByRole('link',{name:'Orders'}).click();
 const signIn=page.getByRole('link',{name:'Sign in',exact:true});
 await expect(signIn).toBeVisible();
 await expect(signIn).toHaveAttribute('href','/account?next=/orders');
 await expect(page.getByRole('heading',{name:'History',exact:true})).toHaveCount(0);
 await expect(page.locator('.order-history-list')).toHaveCount(0);
 await expect(nav.getByRole('link',{name:'Orders'})).toHaveAttribute('aria-current','page');
 await expect(page.getByLabel('Opening Nestly')).toBeHidden();
});

test('a document launch shows the branded splash, reduces motion and clears even if hydration stalls',async({page,browserName})=>{
 await page.setViewportSize({width:390,height:844});
 await page.emulateMedia({reducedMotion:'reduce'});
 await page.addInitScript(iosStandalone);
 await mockGuest(page);
 // Hold the client bundles to see the actual server-rendered launch, not a fabricated overlay.
 let release!:()=>void;
 const until=new Promise<void>(r=>{release=r});
 await page.route('**/_next/static/**/*.js',async r=>{await until;await r.continue().catch(()=>{})});
 try{
  await page.goto('/',{waitUntil:'commit'});
  const splash=page.getByLabel('Opening Nestly');
  await expect(splash).toBeVisible();
  await expect(splash).toHaveCSS('animation-name','none');
  // A screenshot should not wait on the blocked fonts and client bundles.
  if(process.env.NESTLY_PWA_EVIDENCE)await page.screenshot({path:join(process.env.NESTLY_PWA_EVIDENCE,browserName+'-00-launch.png'),timeout:2300});
  await expect(splash).toBeHidden({timeout:5000});
 }finally{release()}
 await expect(page.getByRole('dialog')).toBeVisible();
});

test('service worker activates, keeps only the offline shell, and serves it offline',async({page,context})=>{
 await page.goto('/store');
 await expect.poll(()=>page.evaluate(()=>navigator.serviceWorker.controller!==null),{timeout:10000}).toBe(true);
 const entries=await page.evaluate(async()=>{
  const keys=(await caches.keys()).filter(k=>k.startsWith('nestly-offline-'));
  return (await Promise.all(keys.map(async key=>(await (await caches.open(key)).keys()).map(r=>new URL(r.url).pathname)))).flat();
 });
 expect(entries).toEqual(['/offline.html']);
 await context.setOffline(true);
 try{
  await page.goto('/orders');
  await expect(page.getByRole('heading',{level:1})).toContainText('offline',{ignoreCase:true});
 }finally{await context.setOffline(false)}
});

test('desktop and tablet installed layouts use the correct navigation without horizontal overflow',async({page})=>{
 await page.addInitScript(iosStandalone);
 await page.addInitScript(()=>localStorage.setItem('nestly-onboarding-v1','done'));
 await mockGuest(page);
 for(const width of [768,1440]){
  await page.setViewportSize({width,height:920});
  await page.goto('/');
  await expect(page.locator('.student-welcome h1')).toContainText('Welcome to Nestly');
  const nav=page.getByRole('navigation',{name:width<=800?'Student navigation':'Main navigation'});
  await expect(nav.getByRole('link',{name:'Home'})).toHaveAttribute('aria-current','page');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 }
});

test('standalone display mode works independently of the iOS-specific flag',async({page})=>{
 await page.addInitScript(()=>{
  const real=window.matchMedia.bind(window);
  window.matchMedia=query=>query==='(display-mode: standalone)'?
   Object.assign(new EventTarget(),{matches:true,media:query,onchange:null}) as unknown as MediaQueryList:real(query);
 });
 await mockGuest(page);
 await page.goto('/');
 await expect(page).toHaveURL(/\/home$/);
 await expect(page.getByRole('dialog')).toBeVisible();
});
