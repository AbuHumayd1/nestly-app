import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {setTimeout as delay} from 'node:timers/promises';

test('compiled Worker serves authenticated pages and assets while rejecting anonymous access', {timeout:90000}, async () => {
  const port = 8793;
  const origin = `http://127.0.0.1:${port}`;
  const server = spawn(process.execPath, ['node_modules/wrangler/bin/wrangler.js', 'dev', '--local', '--ip', '127.0.0.1', '--port', String(port), '--var', 'STAGING_ACCESS_PASSWORD:synthetic-password'], {
    env:{...process.env, WRANGLER_SEND_METRICS:'false'}, stdio:['ignore','pipe','pipe'],
  });
  let logs = '';
  server.stdout.on('data', data => {logs = (logs+data).slice(-10000);});
  server.stderr.on('data', data => {logs = (logs+data).slice(-10000);});
  const headers = {Authorization:`Basic ${btoa('nestly:synthetic-password')}`};
  try {
    let ready = false;
    for (let attempt=0; attempt<100; attempt++) {
      try {ready = (await fetch(origin, {signal:AbortSignal.timeout(500)})).status === 401;} catch {}
      if (ready || server.exitCode !== null) break;
      await delay(500);
    }
    assert.ok(ready, `Worker did not start: ${logs}`);
    for (const path of ['/', '/pay', '/eats', '/cart', '/products/test/1', '/shops/test/1', '/offline.html', '/sw.js', '/manifest.webmanifest']) {
      const denied = await fetch(origin+path);
      assert.equal(denied.status, 401, path);
      assert.equal(denied.headers.get('Cache-Control'), 'no-store');
      assert.equal(denied.headers.get('X-Robots-Tag'), 'noindex, nofollow, noarchive');
      const allowed = await fetch(origin+path, {headers});
      assert.equal(allowed.status, 200, `${path}: ${logs}`);
      assert.equal(allowed.headers.get('Cache-Control'), 'no-store');
      assert.equal(allowed.headers.get('X-Robots-Tag'), 'noindex, nofollow, noarchive');
      if (path === '/') assert.match(await allowed.text(), /Nestly/);
      if (path === '/manifest.webmanifest') assert.equal((await allowed.json()).short_name, 'Nestly');
    }
  } finally {
    server.kill('SIGTERM');
    await Promise.race([new Promise(resolve => server.once('exit', resolve)), delay(5000)]);
  }
});

test('compiled Worker explicitly serves public preview but keeps media and backend configuration private', {timeout:90000}, async () => {
  const port = 8794;
  const origin = `http://127.0.0.1:${port}`;
  const server = spawn(process.execPath, ['node_modules/wrangler/bin/wrangler.js', 'dev', '--local', '--ip', '127.0.0.1', '--port', String(port), '--var', 'STAGING_ACCESS_MODE:public-preview'], {
    env:{...process.env, WRANGLER_SEND_METRICS:'false'}, stdio:['ignore','pipe','pipe'],
  });
  let logs = '';
  server.stdout.on('data', data => {logs = (logs+data).slice(-10000);});
  server.stderr.on('data', data => {logs = (logs+data).slice(-10000);});
  try {
    let ready = false;
    for (let attempt=0; attempt<100; attempt++) {
      try {ready = (await fetch(origin, {signal:AbortSignal.timeout(500)})).status === 200;} catch {}
      if (ready || server.exitCode !== null) break;
      await delay(500);
    }
    assert.ok(ready, `Public preview Worker did not start: ${logs}`);
    for (const [path,status] of [['/',200],['/pay',200],['/offline.html',200],['/sw.js',200],['/manifest.webmanifest',200],['/media',404],['/media/sample.jpg',404],['/api/v1/session/',503]]) {
      const response = await fetch(origin+path);
      assert.equal(response.status, status, path);
      assert.equal(response.headers.get('X-Robots-Tag'), 'noindex, nofollow, noarchive');
      assert.equal(response.headers.get('Cache-Control'), 'no-store');
      assert.equal(response.headers.get('WWW-Authenticate'), null);
      if (path === '/') assert.match(await response.text(), /Nestly/);
    }
  } finally {
    server.kill('SIGTERM');
    await Promise.race([new Promise(resolve => server.once('exit', resolve)), delay(5000)]);
  }
});
