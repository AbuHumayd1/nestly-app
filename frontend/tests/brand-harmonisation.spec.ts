import {test,expect} from '@playwright/test';
import fs from 'node:fs';
function luminance(rgb:number[]){return rgb.map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0)}
for(const width of [360,390,768,1440])for(const theme of ['light','dark']){
 test(`approved brand ${theme}, ${width}px: navigation, commerce and contrast`,async({page})=>{
  await page.setViewportSize({width,height:900});
  await page.addInitScript(t=>localStorage.setItem('nestly-theme',t),theme);
  await page.route('**/api/v1/**',route=>route.fulfill({json:route.request().url().includes('/session')?{authenticated:false,csrf:'test'}:{results:[],next:null}}));
  for(const path of ['/','/store','/eats','/care','/cart','/account','/services']){
   await page.goto(path);
   await expect(page.locator('html')).toHaveAttribute('data-theme',theme);
   await expect(page.locator('.nestly-header').getByRole('combobox',{name:'Appearance'})).toHaveCount(0);
   await expect(page.locator('.nestly-header').getByText('Appearance',{exact:true})).toHaveCount(0);
   const logo=page.locator('.nestly-header-logo');await expect(logo).toHaveAttribute('src',`/brand/nestly-logo${theme==='dark'?'-dark':''}.png`);
   await expect.poll(()=>logo.evaluate((im:HTMLImageElement)=>im.complete&&im.naturalWidth>0)).toBe(true);
   expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),path).toBe(true);
   if(path==='/account'){
    await expect(page.getByRole('region',{name:'Appearance'})).toBeVisible();
    const option=page.getByRole('switch',{name:'Dark mode'});
    await expect(option).toHaveAttribute('aria-checked',String(theme==='dark'));
    const colors=await page.getByText('Dark mode',{exact:true}).evaluate(el=>{
     const css=getComputedStyle(el);let b:Element|null=el,bg=css.backgroundColor;
     while(bg==='rgba(0, 0, 0, 0)'&&b?.parentElement){b=b.parentElement;bg=getComputedStyle(b).backgroundColor;}
     return [css.color,bg].map(s=>(s.match(/[\d.]+/g)||[]).slice(0,3).map(Number));
    });
    const [fg,bg]=colors.map(luminance);expect((Math.max(fg,bg)+.05)/(Math.min(fg,bg)+.05),'Account appearance text contrast').toBeGreaterThanOrEqual(4.5);
    const border=await page.getByLabel('Username',{exact:true}).evaluate(el=>{const css=getComputedStyle(el);return [css.borderTopColor,css.backgroundColor].map(s=>(s.match(/[\d.]+/g)||[]).slice(0,3).map(Number))});
    const [a,b]=border.map(luminance);expect((Math.max(a,b)+.05)/(Math.min(a,b)+.05),'sign-in field boundary contrast').toBeGreaterThanOrEqual(3);
   }
   expect(await page.locator('body').evaluate(el=>getComputedStyle(el).fontFamily)).toMatch(/^Inter(?:,|$)/);
   if(path==='/'&&theme==='dark'){
    const overlays=await page.locator('.flagship-category').evaluateAll(els=>els.map(el=>getComputedStyle(el,'::after').backgroundImage));
    expect(overlays).toHaveLength(2);
    ['169, 47, 25','89, 49, 121'].forEach((rgb,i)=>expect(overlays[i]).toContain(rgb));
   }
   if([390,1440].includes(width)&&['/','/eats','/account'].includes(path)){
    await page.evaluate(async()=>{document.querySelectorAll('img').forEach(im=>im.loading='eager');await document.fonts.ready;await Promise.all([...document.images].map(im=>im.decode().catch(()=>{})))});
    fs.mkdirSync('test-results/phase754b-previews',{recursive:true});
    await page.screenshot({path:`test-results/phase754b-previews/${path==='/'?'home':path.slice(1)}-${theme}-${width}.png`,fullPage:true});
   }
  }
 });
}
test('appearance override persists, follows system only when selected, and works with blocked storage',async({page})=>{
 await page.emulateMedia({colorScheme:'dark'});await page.goto('/account');
 await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
 const open=()=>expect(page.getByRole('region',{name:'Appearance'})).toBeVisible();
 await open();await page.getByRole('switch',{name:'Dark mode'}).click();
 await page.goto('/eats');await expect(page.locator('html')).toHaveAttribute('data-theme','light');
 await page.emulateMedia({colorScheme:'light'});await page.emulateMedia({colorScheme:'dark'});
 await expect(page.locator('html')).toHaveAttribute('data-theme','light');
 await page.goto('/account');await open();await page.getByRole('button',{name:'Follow device appearance'}).click();
 await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
 await page.emulateMedia({colorScheme:'light'});await expect(page.locator('html')).toHaveAttribute('data-theme','light');
 await page.addInitScript(()=>{Storage.prototype.getItem=()=>{throw new Error('blocked')};Storage.prototype.setItem=()=>{throw new Error('blocked')}});
 await page.reload();await open();await page.getByRole('switch',{name:'Dark mode'}).click();
 await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
 await expect(page.locator('meta[name="theme-color"]')).toHaveAttribute('content','#211B25');
});
test('static offline page preserves the approved artwork and remembered dark appearance without API access',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('nestly-theme','dark'));
 const api:string[]=[];page.on('request',request=>{if(new URL(request.url()).pathname.startsWith('/api/'))api.push(request.url())});
 await page.goto('/offline.html');
 await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
 await expect(page.getByRole('heading',{name:'You’re offline'})).toBeVisible();
 await expect.poll(()=>page.getByRole('img',{name:'Nestly'}).evaluate((im:HTMLImageElement)=>im.complete&&im.naturalWidth>0)).toBe(true);
 await expect(page.getByRole('button',{name:'Try again'})).toBeVisible();expect(api).toEqual([]);
});


for (const scheme of ['dark','light'] as const) {
  test(`blocked storage follows system ${scheme} before React hydrates`, async ({page}) => {
    await page.emulateMedia({colorScheme:scheme});
    await page.addInitScript(() => {
      Storage.prototype.getItem = () => { throw new Error('Storage blocked'); };
    });
    await page.route('**/_next/static/**', route => {
      if (route.request().resourceType() === 'script') return route.abort();
      return route.continue();
    });
    await page.goto('/', {waitUntil:'domcontentloaded'});
    await expect(page.locator('html')).toHaveAttribute('data-theme',scheme,{timeout:3000});
  });
}


test('sign-in controls, body text and action buttons meet contrast in both themes', async ({page}) => {
  await page.route('**/api/v1/session/', route => route.fulfill({json:{authenticated:false,csrf:'synthetic'}}));
  await page.goto('/account');
  await expect(page.getByRole('region',{name:'Appearance'})).toBeVisible();
  const contrast = async (selector:string, foreground='color') =>
    page.locator(selector).first().evaluate((el, fg) => {
      const style=getComputedStyle(el), ctx=document.createElement('canvas').getContext('2d')!;
      function lum(value:string){
        ctx.clearRect(0,0,1,1);ctx.fillStyle=value;ctx.fillRect(0,0,1,1);
        return Array.from(ctx.getImageData(0,0,1,1).data).slice(0,3).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;}).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
      }
      let bg=style.backgroundColor, current=el;
      while (bg === 'rgba(0, 0, 0, 0)' && current.parentElement){
        current=current.parentElement;bg=getComputedStyle(current).backgroundColor;
      }
      const a=lum(style.getPropertyValue(fg)), b=lum(bg);
      return (Math.max(a,b)+.05)/(Math.min(a,b)+.05);
    },foreground);
  for(const value of ['light','dark']){
    const switcher=page.getByRole('switch',{name:'Dark mode'});
    if(await switcher.getAttribute('aria-checked')!==String(value==='dark')) await switcher.click();
    await expect(page.locator('html')).toHaveAttribute('data-theme',value);
    await expect(page.getByRole('button',{name:'Sign in',exact:true})).toBeVisible();
    for(const selector of ['.account-content form button','.account-content form input','.account-content > p']){
      expect(await contrast(selector), `${value}: ${selector} text`).toBeGreaterThanOrEqual(4.5);
    }
    expect(await contrast('.account-content form input','border-top-color'),`${value}: form boundary`).toBeGreaterThanOrEqual(3);
  }
});
