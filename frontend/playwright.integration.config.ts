import {defineConfig,devices} from '@playwright/test';
import {readFileSync} from 'node:fs';
// Never send synthetic acceptance credentials or financial actions to a hosted API.
const manifest=JSON.parse(readFileSync('.next/routes-manifest.json','utf8'));
const rewrites=Array.isArray(manifest.rewrites)?manifest.rewrites:Object.values(manifest.rewrites).flat();
const api=rewrites.filter((r:any)=>r.source.startsWith('/api/'));
if(api.length<2||api.some((r:any)=>!r.destination.startsWith('http://127.0.0.1:8000/api/')))throw Error('Integration tests require a production build with BACKEND_ORIGIN=http://127.0.0.1:8000. Refusing a non-local API target.');
export default defineConfig({testDir:'./integration',outputDir:'./test-results/integration',workers:1,use:{...devices['iPhone 13'],browserName:'chromium',baseURL:'http://127.0.0.1:3000'},webServer:{command:'npm run start -- --hostname 127.0.0.1',url:'http://127.0.0.1:3000',reuseExistingServer:false}});
