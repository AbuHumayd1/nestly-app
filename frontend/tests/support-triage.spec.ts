import {test,expect} from '@playwright/test';
test.use({serviceWorkers:'block'});
test('campus support filters, replies and independently resolves without financial writes',async({page})=>{
 await page.setViewportSize({width:390,height:844});let state='open',version=1;const actions:string[]=[];const messages:{id:number;body:string;from_reporter:boolean}[]=[];let filtered=false;
 const row=()=>({id:7,kind:'support',body:'Where is collection?',state,version,can_resolve:true,created_at:'2026-12-12T09:00:00Z',order:null,resolution:state==='resolved'?'Instructions supplied':'',messages});
 await page.route('**/api/v1/**',r=>{const req=r.request(),url=new URL(req.url()),path=url.pathname;if(path.endsWith('/session/'))return r.fulfill({json:{authenticated:true,username:'ops',roles:['operations'],csrf:'test'}});if(path.endsWith('/experience/scope/'))return r.fulfill({json:{results:[{id:1,slug:'a',name:'Campus A',can_manage:true}]}});if(path.endsWith('/experience/cases/')){expect(url.searchParams.get('campus')).toBe('a');if(url.searchParams.get('kind')==='support')filtered=true;return r.fulfill({json:{results:state==='open'?[row()]:[],next:null}})}if(path.endsWith('/experience/cases/7/')){if(req.method()==='POST'){const data=req.postDataJSON();actions.push(data.action);if(data.action==='message')messages.push({id:1,body:data.body,from_reporter:false});else{expect(data.version).toBe(1);state='resolved';version=2}}return r.fulfill({json:row()})}return r.fulfill({json:{results:[],next:null}})});
 await test.step('open the authorised campus support workspace',async()=>{
  await page.goto('/operations');
  await page.getByRole('group',{name:'Campus workspace'}).getByRole('button',{name:'Support',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Support & disputes',exact:true})).toBeVisible();
 });
 await test.step('filter support cases and wait for the matching result',async()=>{
  const caseType=page.getByLabel('Case type',{exact:true});
  await expect(caseType).toBeVisible();
  const result=page.waitForResponse(response=>{const url=new URL(response.url());return response.ok()&&url.pathname==='/api/v1/experience/cases/'&&url.searchParams.get('campus')==='a'&&url.searchParams.get('kind')==='support';},{timeout:8000});
  await Promise.all([result,caseType.selectOption('support',{timeout:8000})]);
  await expect(caseType).toHaveValue('support');
  await expect(page.getByText('Loading support cases…',{exact:true})).toBeHidden();
  expect(filtered).toBeTruthy();
 });
 await test.step('open the conversation and send a reply',async()=>{
  await page.getByRole('button',{name:'Open conversation 7',exact:true}).click({timeout:8000});
  const conversation=page.getByRole('region',{name:'Case conversation'});
  await expect(conversation).toBeVisible();
  await conversation.getByLabel('Reply or resolution').fill('Please use the main gate',{timeout:8000});
  await conversation.getByRole('button',{name:'Send support reply'}).click({timeout:8000});
  await expect(conversation.getByText('Please use the main gate',{exact:true})).toBeVisible();
  await expect(page.getByText('Reply recorded.',{exact:true})).toBeVisible();
 });
 await test.step('record an independent resolution without financial writes',async()=>{
  const conversation=page.getByRole('region',{name:'Case conversation'});
  await conversation.getByLabel('Reply or resolution').fill('Instructions supplied',{timeout:8000});
  await conversation.getByRole('button',{name:'Record independent resolution'}).click({timeout:8000});
  await expect(page.getByText('Independent resolution recorded.',{exact:true})).toBeVisible();
  expect(actions).toEqual(['message','resolve']);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
 });
});
