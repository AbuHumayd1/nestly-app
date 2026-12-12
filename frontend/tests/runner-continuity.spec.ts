import {test,expect,Route} from '@playwright/test';
test.use({serviceWorkers:'block'});
const campuses={results:[{id:1,slug:'a',name:'Campus A'},{id:2,slug:'b',name:'Campus B'}]};
const delivery=(name:string)=>({id:1,order:'11111111-1111-4111-8111-111111111111',point_name:name,runner:1,state:'assigned',version:1});
test('late private queue response cannot reappear after sign out',async({page})=>{
 let authenticated=true;let pending:Route|undefined;
 await page.route('**/api/v1/**',r=>{const path=new URL(r.request().url()).pathname;if(path.endsWith('/session/'))return r.fulfill({json:{authenticated,username:authenticated?'runner-a':null,csrf:'test',roles:authenticated?['runner']:[]}});if(path.endsWith('/campuses/'))return r.fulfill({json:campuses});if(path.endsWith('/deliveries/')){pending=r;return;}return r.fulfill({json:{results:[]}})});
 await page.goto('/delivery');await expect.poll(()=>!!pending).toBeTruthy();authenticated=false;await page.evaluate(()=>window.dispatchEvent(new Event('nestly-session-changed')));
 await expect(page.getByText('Sign in to access delivery records.',{exact:true})).toBeVisible();
 const response=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/v1/deliveries/');await pending!.fulfill({json:{results:[delivery('Private old gate')],next:null}});await response;
 await expect(page.getByText('Private old gate',{exact:true})).toHaveCount(0);await expect(page.getByRole('button',{name:'View delivery 1'})).toHaveCount(0);
});
test('selected campus scopes the queue and ignores a late previous-campus response',async({page})=>{
 let pending:Route|undefined;
 await page.route('**/api/v1/**',r=>{const url=new URL(r.request().url()),path=url.pathname;if(path.endsWith('/session/'))return r.fulfill({json:{authenticated:true,username:'runner-a',csrf:'test',roles:['runner']}});if(path.endsWith('/campuses/'))return r.fulfill({json:campuses});if(path.endsWith('/deliveries/')){if(url.searchParams.get('campus')==='a'){pending=r;return;}return r.fulfill({json:{results:url.searchParams.get('campus')==='b'?[delivery('Campus B gate')]:[],next:null}})}if(path.endsWith('/runner/'))return r.fulfill({json:{id:1,username:'runner-a',verified:true,available:true}});return r.fulfill({json:{enabled:true,results:[]}})});
 await page.goto('/delivery');await page.getByRole('button',{name:'runner',exact:true}).click();await page.getByLabel('Campus',{exact:true}).selectOption('a');await expect.poll(()=>!!pending).toBeTruthy();await page.getByLabel('Campus',{exact:true}).selectOption('b');await expect(page.getByText('Campus B gate',{exact:true})).toBeVisible();
 const response=page.waitForResponse(r=>new URL(r.url()).searchParams.get('campus')==='a');await pending!.fulfill({json:{results:[delivery('Campus A gate')],next:null}});await response;
 await expect(page.getByText('Campus A gate',{exact:true})).toHaveCount(0);await expect(page.getByText('Campus B gate',{exact:true})).toBeVisible();
});
