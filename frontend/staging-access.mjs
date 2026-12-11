import { timingSafeEqual, createHash } from 'node:crypto';
import { Buffer } from 'node:buffer';

const digest = value => createHash('sha256').update(value).digest();
const isolationHeaders = {
  'Cache-Control': 'no-store',
  'X-Robots-Tag': 'noindex, nofollow, noarchive',
};
const realm = 'Basic realm="Nestly staging"';
const unavailable = (message, status = 503) =>
  new Response(message, {status, headers:isolationHeaders});

// Gate the Worker itself, including static assets, before invoking OpenNext.
// Preview skips only this browser-facing challenge; it does not turn off the
// upstream gate, Django authorization or CSRF checks.
export function protectStaging(handler, {proxyFetch = globalThis.fetch} = {}) {
  return async (request, env, ctx) => {
    const mode = env.STAGING_ACCESS_MODE || 'protected';
    if (!['protected', 'public-preview'].includes(mode)) return unavailable('Invalid staging access configuration');
    if (mode === 'protected') {
      if (!env.STAGING_ACCESS_PASSWORD) return unavailable('Staging access is not configured');
      const auth = request.headers.get('Authorization') || '';
      let valid = false;
      if (auth.startsWith('Basic ') && auth.length < 8192) {
        try { valid = timingSafeEqual(digest(atob(auth.slice(6))), digest(`nestly:${env.STAGING_ACCESS_PASSWORD}`)); }
        catch { /* Malformed credentials receive the same challenge. */ }
      }
      if (!valid) return new Response('Restricted staging environment', {
        status:401, headers:{...isolationHeaders, 'WWW-Authenticate':realm},
      });
    }
    const incoming = new URL(request.url);
    if (mode === 'public-preview' && (incoming.pathname === '/media' || incoming.pathname.startsWith('/media/'))) {
      // Raw media is not a public catalogue. Only explicitly reviewed catalogue
      // assets from the public media origin may be published.
      return unavailable('Not found', 404);
    }
    let response;
    try {
      if (incoming.pathname.startsWith('/api/')) {
        // Preserve the existing same-origin API contract without relying on a
        // redirect from the adapter, which could discard POST bodies.
        let target;
        try {
          target = new URL(env.BACKEND_ORIGIN);
          if (target.protocol !== 'https:' || target.username || target.password ||
              target.pathname !== '/' || target.search || target.hash) throw Error();
        } catch { return unavailable('Staging backend is not configured'); }
        target.pathname = incoming.pathname.endsWith('.pdf') ? incoming.pathname : incoming.pathname.replace(/\/?$/, '/');
        target.search = incoming.search;
        const forwardedHeaders = new Headers(request.headers);
        for (const name of ['host', 'connection', 'transfer-encoding', 'x-nestly-staging-transport']) forwardedHeaders.delete(name);
        if (mode === 'public-preview') {
          // This server-only secret is used solely for the configured HTTPS
          // Django staging origin. Browser sessions and CSRF pass independently.
          if (!env.STAGING_BACKEND_PASSWORD) return unavailable('Staging backend access is not configured');
          forwardedHeaders.delete('Authorization');
          forwardedHeaders.set('X-Nestly-Staging-Transport', Buffer.from(env.STAGING_BACKEND_PASSWORD, 'utf8').toString('base64'));
        }
        const forwarded = new Request(target, new Request(request, {headers:forwardedHeaders, redirect:'manual'}));
        response = await proxyFetch(forwarded, {redirect:'manual', cache:'no-store'});
        if (mode === 'public-preview' && response.status === 401 && response.headers.get('WWW-Authenticate') === realm) {
          return unavailable('Staging backend access is unavailable');
        }
      } else {
        response = await handler.fetch(request, env, ctx);
      }
    } catch {
      return unavailable('Staging is temporarily unavailable', 502);
    }
    const result = new Response(response.body, response);
    for (const [name,value] of Object.entries(isolationHeaders)) result.headers.set(name, value);
    return result;
  };
}
