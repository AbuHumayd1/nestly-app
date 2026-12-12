import {test,expect} from '@playwright/test';
test.use({serviceWorkers:'block'});
test('private mobile inbox acknowledges notices',async({page})=>{
 await page.setViewportSize({width:390,height:844});let unread=true;
 await page.route('**/api/v1/**',r=>{const path=new URL(r.request().url()).pathname;if(path.endsWith('/session/'))return r.fulfill({json:{authenticated:true,username:'student',roles:['customer'],csrf:'test'}});if(path==='/api/v1/campuses/')return r.fulfill({json:[{id:1,name:'Campus A',slug:'a'}]});if(path==='/api/v1/experience/inbox/1/'){unread=false;return r.fulfill({json:{id:1,read_at:'2026-12-12T12:00:00Z'}})}if(path==='/api/v1/experience/inbox/')return r.fulfill({json:{results:[{id:1,title:'Family invitation',body:'Review the amount and consent.',href:'/family',read_at:unread?null:'2026-12-12'}],unread:unread?1:0,next:null}});return r.fulfill({json:{results:[],next:null}})});
 await page.goto('/inbox');await expect(page.getByText('1 unread updates')).toBeVisible();await page.getByRole('button',{name:'Mark read',exact:true}).click();await expect(page.getByText('0 unread updates')).toBeVisible();expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
});
test('signed-out inbox never requests private records',async({page})=>{
 let privateReads=0;await page.route('**/api/v1/**',r=>{if(new URL(r.request().url()).pathname.endsWith('/session/'))return r.fulfill({json:{authenticated:false,csrf:'test'}});privateReads++;return r.fulfill({json:{results:[]}})});await page.goto('/inbox');await expect(page.getByText('Sign in for private updates')).toBeVisible();expect(privateReads).toBe(0);
});
