import type { Metadata, Viewport } from 'next';
import './globals.css';
import AppShell from './app-shell';
import ThemeControl from './components/theme-control';
import InstallApp from './install-app';
import InstalledLaunch from './installed-launch';
import {InstalledProvider} from './lib/installed';
import './installed.css';
import './hcd.css';
import './consumer-design.css';
import {SessionProvider} from './lib/session-context';
import {CartProvider} from './lib/cart';
export const metadata: Metadata = { title: 'Nestly', description: 'A little closer to home.', manifest: '/manifest.webmanifest', appleWebApp: {capable:true,title:'Nestly',statusBarStyle:'default'}, icons:{apple:'/icons/wordmark-apple.png',icon:'/icons/wordmark-192.png'} };
export const viewport:Viewport={themeColor:"#FAF6F0",viewportFit:"cover"};
const earlyAppearanceAndLaunch = `(function(){
 var root=document.documentElement,t;
 try{t=localStorage.getItem("nestly-theme")}catch{}
 root.dataset.theme=t==="dark"||t!=="light"&&matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";
 if(!matchMedia("(display-mode: standalone)").matches&&!navigator.standalone)return;
 root.dataset.nestlyLaunching="true";
 var logo=document.createElement("link");
 logo.rel="preload";logo.as="image";logo.href="/brand/nestly-logo-dark.png";
 document.head.appendChild(logo);
 var clear=function(){delete root.dataset.nestlyLaunching};
 var failSafe=setTimeout(clear,4500);
 var observer=new MutationObserver(arm);
 function arm(){
  if(!document.querySelector("[data-nestly-splash]"))return;
  observer.disconnect();
  requestAnimationFrame(function(){
   clearTimeout(failSafe);
   setTimeout(clear,2400);
  });
 }
 observer.observe(root,{childList:true,subtree:true});arm();
})()`;

export default function RootLayout({children}: Readonly<{children: React.ReactNode}>) {
 return <html lang="en-GB" suppressHydrationWarning><head><script dangerouslySetInnerHTML={{__html:earlyAppearanceAndLaunch}}/></head><body><SessionProvider><InstalledProvider><CartProvider><ThemeControl/><InstalledLaunch/><div className="nestly-app-layer"><AppShell>{children}</AppShell><InstallApp/></div></CartProvider></InstalledProvider></SessionProvider></body></html>;
}
