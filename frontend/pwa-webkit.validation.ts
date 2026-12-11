import {defineConfig,devices} from '@playwright/test';
export default defineConfig({
 testDir:'./tests',testMatch:/(installed-(experience|onboarding)|hcd-launch|phase8-catalogue|hcd-discovery|device-checkout-followup)\.spec\.ts/,
 workers:2,use:{...devices['iPhone 13'],browserName:'webkit',baseURL:'http://127.0.0.1:3000'},
 webServer:{command:'npm run start -- --hostname 127.0.0.1',url:'http://127.0.0.1:3000',reuseExistingServer:false}
});
