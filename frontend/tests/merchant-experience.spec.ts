import {test,expect} from '@playwright/test';
test.use({serviceWorkers:'block'});
for(const width of [320,390,1440])test(`merchant queue and settings fit ${width}`,async({page})=>{
 await page.setViewportSize({width,height:900});
 await page.route('**/api/v1/session/',r=>r.fulfill({json:{authenticated:true,username:'seller',roles:['merchant'],csrf:'test'}}));
 await page.route('**/api/v1/campuses/',r=>r.fulfill({json:{results:[{slug:'a',name:'Campus A'}]}}));
 await page.route('**/api/v1/merchant/',r=>r.fulfill({json:{results:[{id:1,name:'Kitchen'}]}}));
 await page.route('**/api/v1/merchant/applications/',r=>r.fulfill({json:{results:[]}}));
 await page.route('**/api/v1/merchant/1/products/?*',r=>r.fulfill({json:{results:[],next:null}}));
 await page.route('**/api/v1/merchant/1/profile/',r=>r.fulfill({json:{name:'Kitchen',description:'Campus meals',version:1,accepting_orders:true,schedule_enabled:false,preparation_minutes:20,hours:[]}}));
 await page.route('**/api/v1/merchant/1/dashboard/',r=>r.fulfill({json:{gross_product_sales_kobo:10000,orders:1,units:1,net_recognized_earnings_kobo:0,note:'Not a bank balance or payout.'}}));
 let ready=false;
 await page.route('**/api/v1/merchant/1/orders/',r=>r.fulfill({json:{results:[{id:'test-order',total_kobo:10000,paused:false,lines:[{name:'Rice',quantity:1}],delivery:{state:ready?'preparing':'requested',version:ready?2:1,point:'Main gate'}}]}}));
 await page.route('**/api/v1/merchant/1/orders/test-order/',r=>{expect(r.request().postDataJSON()).toEqual({action:'prepare',version:1});ready=true;return r.fulfill({json:{state:'preparing',version:2}})});
 await page.goto('/merchant');await expect(page.getByRole('heading',{name:'Incoming orders'})).toBeVisible();
 await page.getByRole('button',{name:'Accept & prepare'}).click();await expect(page.getByRole('button',{name:'Ready for collection'})).toBeVisible();
 await page.getByText('Opening hours, preparation & storefront',{exact:true}).click();
 await page.getByLabel('Use weekly hours').check();await page.getByLabel('Monday',{exact:true}).check();await expect(page.getByLabel('Opens',{exact:true})).toHaveValue('09:00');
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
});

test('customer storefront explains when new orders are closed',async({page})=>{
 await page.route('**/api/v1/**',r=>{const path=new URL(r.request().url()).pathname;if(path==='/api/v1/session/')return r.fulfill({json:{authenticated:false,csrf:'test'}});if(path==='/api/v1/campuses/')return r.fulfill({json:{results:[{slug:'a',id:1,name:'Campus A'}]}});if(path==='/api/v1/campuses/a/merchants/1/')return r.fulfill({json:{id:1,name:'Night kitchen',campus:1,featured:false,description:'Fresh campus meals',open_now:false,preparation_minutes:20}});return r.fulfill({json:{results:[],count:0,next:null}})});
 await page.goto('/shops/a/1?domain=eats');await expect(page.getByRole('heading',{name:'Night kitchen',exact:true})).toBeVisible();await expect(page.getByText('Closed for new orders',{exact:true})).toBeVisible();await expect(page.getByText('Fresh campus meals',{exact:true})).toBeVisible();
});
