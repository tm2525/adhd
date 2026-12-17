// Health Hub relay for Oura (Cloudflare Worker).
// Oura's API refuses requests sent straight from a web page. This passes Health Hub's
// read-only requests on to Oura and returns the answer. It stores and logs nothing,
// and only answers the Health Hub site named below.
const ALLOWED_ORIGIN = 'https://tm2525.github.io';

export default {
  async fetch(request) {
    const cors = {
      'Access-Control-Allow-Origin': ALLOWED_ORIGIN,
      'Access-Control-Allow-Headers': 'authorization',
      'Access-Control-Allow-Methods': 'GET, OPTIONS',
      'Access-Control-Max-Age': '86400',
      'Vary': 'Origin',
    };
    if (request.method === 'OPTIONS') return new Response(null, {status: 204, headers: cors});
    const url = new URL(request.url);
    const allowed = request.method === 'GET' &&
      request.headers.get('Origin') === ALLOWED_ORIGIN &&
      url.pathname.startsWith('/v2/usercollection/');
    if (!allowed) return new Response('Health Hub relay: request not allowed.', {status: 403, headers: cors});
    const upstream = await fetch('https://api.ouraring.com' + url.pathname + url.search, {
      headers: {Authorization: request.headers.get('Authorization') || ''},
    });
    return new Response(upstream.body, {
      status: upstream.status,
      headers: {...cors, 'Content-Type': upstream.headers.get('Content-Type') || 'application/json', 'Cache-Control': 'no-store'},
    });
  },
};
