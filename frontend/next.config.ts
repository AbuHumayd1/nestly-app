import type { NextConfig } from 'next';
const config: NextConfig = {
  // Preserve Django API slashes; stripping them creates a Next/Django redirect loop.
  skipTrailingSlashRedirect: true,
  async rewrites() {
    const origin = process.env.BACKEND_ORIGIN || 'http://127.0.0.1:8000';
    return [
      {source:'/api/:document(.*\\.pdf)',destination:origin+'/api/:document'},
      {source:'/api/:path*',destination:origin+'/api/:path*/'},
      {source:'/media/:path*',destination:origin+'/media/:path*'},
    ];
  },
};
export default config;
