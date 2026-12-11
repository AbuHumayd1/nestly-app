import test from 'node:test';
import assert from 'node:assert/strict';
import {protectStaging} from '../staging-access.mjs';
const env = {STAGING_ACCESS_PASSWORD:'synthetic-password', BACKEND_ORIGIN:'https://backend.example'};
const authorization = `Basic ${btoa('nestly:synthetic-password')}`;

test('pages, assets and APIs fail closed without valid credentials or configuration', async () => {
  let calls = 0;
  const fetch = protectStaging({fetch: () => {calls++; return new Response('private');}});
  for (const path of ['/', '/_next/static/chunk.js', '/brand/logo.png', '/api/v1/me/']) {
    for (const auth of ['', 'Basic !!!', `Basic ${btoa('other:synthetic-password')}`, `Basic ${btoa('nestly:wrong')}`]) {
      const response = await fetch(new Request('https://staging.example'+path, {headers:{Authorization:auth}}), env, {});
      assert.equal(response.status, 401);
      assert.equal(response.headers.get('WWW-Authenticate'), 'Basic realm="Nestly staging"');
      assert.equal(response.headers.get('Cache-Control'), 'no-store');
    }
  }
  assert.equal((await fetch(new Request('https://staging.example'), {}, {})).status, 503);
  assert.equal(calls, 0);
});

test('authenticated POST preserves credentials, CSRF, body, cookies and download headers', async () => {
  const request = new Request('https://staging.example/api/v1/orders/', {
    method:'POST', headers:{Authorization:authorization, Cookie:'sessionid=synthetic', 'X-CSRFToken':'synthetic'}, body:'payload',
  });
  const fetch = protectStaging({fetch: () => {throw Error('API must bypass adapter rewrites');}}, {proxyFetch: async passed => {
    assert.equal(passed.url, 'https://backend.example/api/v1/orders/');
    assert.equal(passed.method, 'POST');
    assert.equal(passed.headers.get('Authorization'), authorization);
    assert.equal(passed.headers.get('Cookie'), 'sessionid=synthetic');
    assert.equal(passed.headers.get('X-CSRFToken'), 'synthetic');
    assert.equal(await passed.text(), 'payload');
    return new Response('pdf', {status:201,headers:{'Set-Cookie':'sessionid=new; Secure; HttpOnly', 'Content-Disposition':'attachment; filename="report.pdf"'}});
  }});
  const response = await fetch(request, env, {});
  assert.equal(response.status, 201);
  assert.equal(response.headers.get('Set-Cookie'), 'sessionid=new; Secure; HttpOnly');
  assert.equal(response.headers.get('Content-Disposition'), 'attachment; filename="report.pdf"');
  assert.equal(response.headers.get('Cache-Control'), 'no-store');
  assert.equal(await response.text(), 'pdf');
});

test('API forwarding preserves methods, query strings and exact PDF paths without redirects', async () => {
  for (const [method,path,expected] of [
    ['POST','/api/v1/session','/api/v1/session/'],
    ['PATCH','/api/v1/merchant/1/products/2/','/api/v1/merchant/1/products/2/'],
    ['DELETE','/api/v1/session/','/api/v1/session/'],
    ['GET','/api/v1/campuses/test/finance/ledger.pdf?scope=campus','/api/v1/campuses/test/finance/ledger.pdf?scope=campus'],
  ]) {
    let forwarded=false;
    const serve=protectStaging({fetch:()=>{throw Error('Unexpected adapter call');}}, {proxyFetch:async (req, options)=>{
      forwarded=true;assert.equal(req.url,'https://backend.example'+expected);assert.equal(req.method,method);
      assert.equal(options.redirect,'manual');assert.equal(options.cache,'no-store');
      if(method!=='GET')assert.equal(await req.text(),'body');
      return new Response('ok');
    }});
    const req=new Request('https://staging.example'+path,{method,headers:{Authorization:authorization},...(method==='GET'?{}:{body:'body'})});
    assert.equal((await serve(req,env,{})).status,200);assert.ok(forwarded);
  }
});

test('missing or unsafe backend configuration never forwards authenticated API requests', async () => {
  const serve=protectStaging({fetch:()=>{throw Error('No fallback allowed');}}, {proxyFetch:()=>{throw Error('No forwarding allowed');}});
  for(const origin of [undefined,'http://backend.example','https://user:secret@backend.example']) {
    const response=await serve(new Request('https://staging.example/api/v1/session/',{headers:{Authorization:authorization}}),{...env,BACKEND_ORIGIN:origin},{});
    assert.equal(response.status,503);
  }
});

test('explicit public preview serves anonymous pages without a password and prevents indexing', async () => {
  const serve = protectStaging({fetch: () => new Response('preview')});
  const response = await serve(new Request('https://staging.example/'), {STAGING_ACCESS_MODE:'public-preview'}, {});
  assert.equal(response.status, 200);
  assert.equal(await response.text(), 'preview');
  assert.equal(response.headers.get('Cache-Control'), 'no-store');
  assert.equal(response.headers.get('X-Robots-Tag'), 'noindex, nofollow, noarchive');
  assert.equal(response.headers.get('WWW-Authenticate'), null);
});

test('public preview delegates API authentication to backend and preserves denial and CSRF', async () => {
  const serve = protectStaging({fetch: () => {throw Error('Unexpected adapter call');}}, {
    proxyFetch: async (req, options) => {
      assert.equal(req.url, 'https://backend.example/api/v1/orders/');
      assert.equal(req.method, 'POST');
      assert.equal(req.headers.get('Authorization'), null);
      assert.equal(req.headers.get('X-Nestly-Staging-Transport'), btoa('synthetic-upstream'));
      assert.equal(req.headers.get('Origin'), 'https://staging.example');
      assert.equal(req.headers.get('X-CSRFToken'), 'synthetic');
      assert.equal(req.headers.get('Cookie'), 'sessionid=synthetic');
      assert.equal(await req.text(), 'payload');
      assert.equal(options.redirect, 'manual');
      assert.equal(options.cache, 'no-store');
      return new Response('Forbidden', {status:403});
    }
  });
  const response = await serve(new Request('https://staging.example/api/v1/orders/', {method:'POST', headers:{Cookie:'sessionid=synthetic','X-CSRFToken':'synthetic',Origin:'https://staging.example',Authorization:'Basic client-supplied','X-Nestly-Staging-Transport':'client-supplied'},body:'payload'}), {STAGING_ACCESS_MODE:'public-preview',BACKEND_ORIGIN:'https://backend.example',STAGING_BACKEND_PASSWORD:'synthetic-upstream'}, {});
  assert.equal(response.status,403);
  assert.equal(response.headers.get('Cache-Control'),'no-store');
  assert.equal(response.headers.get('X-Robots-Tag'),'noindex, nofollow, noarchive');
});

test('unknown access modes fail closed, and protected mode can be restored', async () => {
  const serve = protectStaging({fetch: () => new Response('private')});
  const req = new Request('https://staging.example/');
  assert.equal((await serve(req, {...env,STAGING_ACCESS_MODE:'typo'}, {})).status,503);
  assert.equal((await serve(req, {...env,STAGING_ACCESS_MODE:'protected'}, {})).status,401);
  assert.equal((await serve(req, {STAGING_ACCESS_MODE:'protected'}, {})).status,503);
});

test('public preview never opens raw media and fails closed when backend access is not configured', async () => {
  let calls=0;
  const handler={fetch:()=>{calls++;return new Response('unexpected')}};
  const serve=protectStaging(handler,{proxyFetch:handler.fetch});
  const preview={STAGING_ACCESS_MODE:'public-preview',BACKEND_ORIGIN:'https://backend.example'};
  for (const [path,status] of [['/media',404],['/media/product/test.jpg',404],['/api/v1/session/',503]]) {
    const res=await serve(new Request('https://staging.example'+path),preview,{});
    assert.equal(res.status,status);
    assert.equal(res.headers.get('Cache-Control'),'no-store');
    assert.equal(res.headers.get('X-Robots-Tag'),'noindex, nofollow, noarchive');
  }
  assert.equal(calls,0);
});

test('public preview does not expose the upstream challenge or gateway failure details', async () => {
  const request=new Request('https://staging.example/api/v1/session/');
  const preview={STAGING_ACCESS_MODE:'public-preview',BACKEND_ORIGIN:'https://backend.example',STAGING_BACKEND_PASSWORD:'synthetic-upstream'};
  const handler={fetch:()=>{throw Error('unexpected handler')}};
  const rejected=await protectStaging(handler,{
    proxyFetch:()=>new Response('upstream details',{status:401,headers:{'WWW-Authenticate':'Basic realm="Nestly staging"'}})
  })(request,preview,{});
  assert.equal(rejected.status,503);
  assert.equal(rejected.headers.get('WWW-Authenticate'),null);
  assert.doesNotMatch(await rejected.text(),/upstream details|synthetic-upstream/);
  const unreachable=await protectStaging(handler,{proxyFetch:()=>{throw Error('internal details')}})(request,preview,{});
  assert.equal(unreachable.status,502);
  assert.equal(unreachable.headers.get('Cache-Control'),'no-store');
  assert.equal(unreachable.headers.get('X-Robots-Tag'),'noindex, nofollow, noarchive');
  assert.doesNotMatch(await unreachable.text(),/internal details/);
});
