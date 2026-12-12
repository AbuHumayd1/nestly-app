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

test('order again uses current prices without placing a new reservation',async({page})=>{
 const id='11111111-1111-4111-8111-111111111111';let previews=0;let writes=0;
 const order={id,state:'paid',total_kobo:10000,payment_state:'verified',lines:[{product_id:7,name:'Rice',quantity:2,unit_kobo:5000}]};
 await page.route('**/api/v1/**',r=>{const req=r.request(),path=new URL(req.url()).pathname;if(path.endsWith('/session/'))return r.fulfill({json:{authenticated:true,username:'student',roles:['customer'],csrf:'test'}});if(req.method()!=='GET')writes++;if(path.endsWith('/repeat/')){previews++;return r.fulfill({json:{campus:{id:1,slug:'a',name:'Campus A'},items:[{quantity:2,product:{id:7,name:'Rice',description:'Lunch',price_kobo:6000,category:'eats',merchant:1,merchant_name:'Shop',image:null,featured:false,available:true}}],unavailable:[],can_feedback:false,note:'Current prices and availability.'}})}if(path==='/api/v1/orders/')return r.fulfill({json:{results:[order],next:null}});if(path==='/api/v1/orders/'+id+'/')return r.fulfill({json:order});return r.fulfill({json:{results:[],next:null}})});
 await page.goto('/orders?order='+id);await expect(page.getByRole('button',{name:'Order again & feedback'})).toBeVisible();expect(previews).toBe(0);await page.getByRole('button',{name:'Order again & feedback'}).click();await expect(page.getByText('Current prices and availability.')).toBeVisible();await page.getByRole('button',{name:'Add available items to empty cart'}).click();await expect(page.getByText('Available items added at current prices. Review your cart before reserving.')).toBeVisible();expect(previews).toBe(1);expect(writes).toBe(0);
});
test('account switching hides the previous customer order immediately',async({page})=>{
 let username='first';const id='11111111-1111-4111-8111-111111111111';
 await page.route('**/api/v1/**',r=>{const path=new URL(r.request().url()).pathname;if(path.endsWith('/session/'))return r.fulfill({json:{authenticated:true,username,roles:['customer'],csrf:'test'}});if(path==='/api/v1/orders/')return r.fulfill({json:{results:username==='first'?[{id,state:'paid',total_kobo:10000,item_name:'First private lunch',lines:[]}]:[],next:null}});return r.fulfill({json:{results:[],next:null}})});
 await page.goto('/orders');await expect(page.getByText('First private lunch',{exact:true})).toBeVisible();username='second';await page.evaluate(()=>window.dispatchEvent(new Event('nestly-session-changed')));await expect(page.getByText('No orders yet',{exact:true})).toBeVisible();await expect(page.getByText('First private lunch',{exact:true})).toHaveCount(0);
});
