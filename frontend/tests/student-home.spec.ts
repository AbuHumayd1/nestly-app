import {test,expect,type Page} from '@playwright/test';
const orderId='10101010-2020-3030-4040-505050505050';
async function api(page:Page,signedIn=true,hasOrders=true){let authenticated=signedIn;await page.route('**/api/v1/**',async route=>{const req=route.request(),path=new URL(req.url()).pathname;if(path==='/api/v1/session/'){if(req.method()==='POST'){const body=req.postDataJSON();if(body.password!=='test-only')return route.fulfill({status:403,json:{detail:'Invalid credentials'}});authenticated=true;}if(req.method()==='DELETE')authenticated=false;return route.fulfill({json:{authenticated,username:authenticated?'Test student':null,display_name:authenticated?'Ada':null,csrf:'test-token'}})}if(path==='/api/v1/orders/')return route.fulfill({json:{results:hasOrders?[{id:orderId,state:'pending',campus:1,total_kobo:125000}]:[],next:null}});if(path==='/api/v1/orders/'+orderId+'/')return route.fulfill({json:{id:orderId,state:'pending',total_kobo:125000,lines:[]}});if(path==='/api/v1/campuses/')return route.fulfill({json:{results:[{id:1,name:'Test campus',slug:'test'}],next:null}});if(path.endsWith('/collection-points/'))return route.fulfill({json:{enabled:true,results:[{id:1,name:'Library collection'}]}});return route.fulfill({json:{results:[],next:null}})});}
for(const width of [320,390,768,1024,1440,1920])test('student home responsive '+width,async({page})=>{
 await api(page);await page.setViewportSize({width,height:900});await page.goto('/');await expect(page).toHaveURL(/\/home$/);await expect(page.getByRole('heading',{level:1})).toHaveText('Hello, Ada.');await expect(page.locator('.student-collection')).toContainText('Library collection');await expect(page.locator('.student-order-list')).toContainText('10101010');await expect(page.locator('.student-verticals a')).toHaveCount(2);await page.evaluate(()=>document.fonts.ready);expect(await page.locator('body').evaluate(el=>getComputedStyle(el).fontFamily)).toMatch(/^Inter(?:,|$)/);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();if(width<=800){const nav=page.getByRole('navigation',{name:'Student navigation'});await expect(nav).toBeVisible();await expect(nav.getByRole('link')).toHaveCount(5);}await page.screenshot({path:`test-results/student-${width}.png`});
});
test('sign in opens student home and sign out removes private UI',async({page})=>{
 await api(page,false);await page.goto('/account');await page.getByLabel('Username',{exact:true}).fill('Test student');await page.getByLabel('Password',{exact:true}).fill('incorrect');await page.getByRole('button',{name:'Sign in',exact:true}).click();await expect(page.locator('.account-content').getByRole('alert')).toContainText('Invalid credentials');await page.getByLabel('Password',{exact:true}).fill('test-only');await page.getByRole('button',{name:'Sign in',exact:true}).click();await expect(page).toHaveURL(/\/home$/);await expect(page.getByRole('heading',{level:1})).toHaveText('Hello, Ada.');await page.goto('/account');await page.getByRole('button',{name:'Sign out',exact:true}).click();await expect(page.getByRole('button',{name:'Sign in',exact:true})).toBeVisible();await expect(page.locator('.account-content')).not.toContainText('Test student');await page.goto('/home');await expect(page.getByRole('heading',{level:1})).toHaveText('Sign in');await expect(page.locator('.student-order-list')).toHaveCount(0);await expect(page.getByRole('navigation',{name:'Student navigation'})).toHaveCount(0);
});
test('campus search and order links open their actual destinations',async({page})=>{
 await api(page);await page.goto('/home');await page.getByRole('textbox',{name:'Search your campus'}).fill('Rice');await page.getByRole('button',{name:'Search catalogue'}).click();await expect(page).toHaveURL(/campus=test/);await expect(page.getByLabel('Search',{exact:true})).toHaveValue('Rice');await expect(page.getByLabel('Campus',{exact:true})).toHaveValue('test');await page.goto('/home');await page.locator('.student-order-list a').first().click();await expect(page.getByRole('heading',{name:'Order details',exact:true})).toBeVisible();
});
test('student empty state, account mobile layout and private record failures',async({page})=>{
 await api(page,true,false);await page.setViewportSize({width:390,height:844});await page.goto('/home');await expect(page.locator('.student-order-empty')).toContainText('No orders yet');await page.goto('/account');await expect(page.getByRole('heading',{name:'Hello, Ada.'})).toBeVisible();expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();await page.screenshot({path:'test-results/account-390.png',fullPage:true});await page.route('**/api/v1/orders/?*',r=>r.fulfill({status:503,json:{}}));await page.goto('/home');await expect(page.locator('.student-orders').getByRole('alert')).toContainText('couldn’t be loaded');await expect(page.getByRole('button',{name:'Retry orders'})).toBeVisible();
});

test('account changes clear previously opened private order details',async({page})=>{
 await api(page);let username='First student';await page.route('**/api/v1/session/',r=>r.fulfill({json:{authenticated:true,username,csrf:'test-token'}}));
 await page.goto('/orders?order='+orderId);await expect(page.getByRole('heading',{name:'Order details',exact:true})).toBeVisible();
 username='Second student';await page.route('**/api/v1/orders/'+orderId+'/',r=>r.fulfill({status:404,json:{detail:'Not found'}}));await page.route('**/api/v1/orders/',r=>r.fulfill({json:{results:[],next:null}}));
 await page.evaluate(()=>window.dispatchEvent(new Event('nestly-session-changed')));
 await expect(page.getByRole('heading',{name:'Order details',exact:true})).toHaveCount(0);await expect(page.getByRole('status')).toContainText('unavailable to your account');
});
for(const width of [390,768,1024,1440,1920])test('account sign-in responsive '+width,async({page})=>{
 await api(page,false);await page.setViewportSize({width,height:900});await page.goto('/account');await expect(page.getByLabel('Username',{exact:true})).toBeVisible();await expect(page.getByLabel('Password',{exact:true})).toBeVisible();await page.evaluate(()=>document.fonts.ready);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();await page.screenshot({path:`test-results/account-signin-${width}.png`});
});
test('a lost session clears private student content and offers recovery',async({page})=>{
 await api(page);await page.goto('/home');await expect(page.locator('.student-order-list')).toContainText('10101010');await page.route('**/api/v1/session/',r=>r.fulfill({status:503,json:{}}));await page.evaluate(()=>window.dispatchEvent(new Event('nestly-session-changed')));await expect(page.locator('.student-order-list')).toHaveCount(0);await expect(page.getByRole('heading',{name:'Sign in'})).toBeVisible();await expect(page.getByRole('button',{name:'Try again',exact:true})).toBeVisible();
});

test('first session resolution preserves a campus selection and search already entered',async({page})=>{
 await api(page);let release!:()=>void;const pending=new Promise<void>(resolve=>{release=resolve});await page.route('**/api/v1/session/',async r=>{await pending;await r.fulfill({json:{authenticated:true,username:'Test student',csrf:'test-token'}})});
 await page.goto('/store');await page.getByLabel('Campus',{exact:true}).selectOption('test');await page.getByLabel('Search',{exact:true}).fill('My campus search');release();await expect(page.locator('.nestly-nav').getByRole('link',{name:'Home',exact:true})).toHaveAttribute('href','/home');await expect(page.getByLabel('Campus',{exact:true})).toHaveValue('test');await expect(page.getByLabel('Search',{exact:true})).toHaveValue('My campus search');
});

test('student home shows real meal records before the campaign and uses one campus selector',async({page})=>{
 await api(page);
 await page.route('**/api/v1/campuses/',r=>r.fulfill({json:{results:[{id:1,name:'Test campus',slug:'test'},{id:2,name:'Other campus',slug:'other'}],next:null}}));
 await page.route('**/api/v1/campuses/test/products/?domain=eats&category=eats&*',r=>r.fulfill({json:{results:[{id:37,category:'eats',name:'Rice and beans',merchant_name:'Test seller',price_kobo:160000,image:null}],next:null}}));
 await page.route('**/api/v1/campuses/other/products/?domain=eats&category=eats&*',r=>r.fulfill({json:{results:[],next:null}}));
 await page.goto('/home');
 const campus=page.getByLabel('Campus',{exact:true});
 await expect(campus).toHaveCount(1);await campus.selectOption('test');
 const discovered=page.getByRole('link',{name:/Rice and beans/});
 await expect(discovered).toHaveAttribute('href','/products/test/37?domain=eats');await expect(discovered).toContainText('₦1,600');
 expect(await page.locator('.student-meals').evaluate(el=>!!(el.compareDocumentPosition(document.querySelector('.hcd-home-aisles')!)&Node.DOCUMENT_POSITION_FOLLOWING))).toBeTruthy();
 await campus.selectOption('other');
 await expect(discovered).toHaveCount(0);
 await expect(page.getByText(/No meals available at Other campus/)).toBeVisible();
});

test('student greeting never falls back to a technical account identifier',async({page})=>{
 await api(page);
 await page.route('**/api/v1/session/',r=>r.fulfill({json:{authenticated:true,username:'student-336cf',display_name:' ',csrf:'synthetic'}}));
 await page.goto('/home');
 await expect(page.getByRole('heading',{level:1})).toHaveText('Welcome to Nestly.');
 await expect(page.locator('.student-welcome')).not.toContainText('student-336cf');
});

test('campus meals and the two storefronts fit without squeezing at 320px',async({page})=>{
 await api(page);
 await page.setViewportSize({width:320,height:740});
 const rows=Array.from({length:4},(_,i)=>({
  id:i+1,name:'Meal '+(i+1)+(i===3?' with an unusually long product name to exercise wrapping':''),
  category:'eats',merchant_name:i>1?'Second seller':'First seller',price_kobo:(1000+i*100)*100,image:null,
 }));
 await page.route('**/api/v1/campuses/test/products/?domain=eats&category=eats&*',r=>r.fulfill({json:{results:rows,next:null}}));
 await page.goto('/home');
 const cards=page.locator('.student-meal');
 await expect(cards).toHaveCount(4);
 expect((await cards.nth(0).boundingBox())!.y).toBe((await cards.nth(1).boundingBox())!.y);
 expect((await cards.nth(2).boundingBox())!.y).toBeGreaterThan((await cards.nth(0).boundingBox())!.y);
 const rail=page.getByRole('navigation',{name:'Shopping collections'});
 expect(await rail.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBeTruthy();
 const eats=rail.getByRole('link',{name:'Nestly Eats',exact:true}),care=rail.getByRole('link',{name:'Nestly Care',exact:true});
 await expect(eats).toHaveAttribute('href','/eats?campus=test');
 await expect(care).toHaveAttribute('href','/care?campus=test');
 await care.focus();await expect(care).toBeFocused();
 expect((await eats.boundingBox())!.y).toBe((await care.boundingBox())!.y);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
});

test('missing display name greets consistently without showing the sign-in identifier',async({page})=>{
 await api(page,true,false);await page.route('**/api/v1/session/',r=>r.fulfill({json:{authenticated:true,csrf:'test',username:'technical-identifier'}}));
 await page.goto('/home');await expect(page.getByRole('heading',{name:'Welcome to Nestly.',exact:true})).toBeVisible();
 await page.goto('/account');await expect(page.getByRole('heading',{name:'Welcome to Nestly.',exact:true})).toBeVisible();
 await expect(page.locator('.account-content')).not.toContainText('technical-identifier');
});
