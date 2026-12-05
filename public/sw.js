// Kee+ app shell service worker (registered from app.js, secure contexts
// only: the tailscale serve HTTPS address and localhost; plain-HTTP LAN
// access runs without it).
//
// iOS kills a home-screen app that sits in the background. Without this
// worker, the relaunch waited for index.html, app.css and every script to be
// revalidated over the network (often a Tailscale reconnect) before anything
// drew. Now the page and its files come from the cache at once, and the
// network check runs in the background.
//
// - One cache per app version (`kee-shell-<v>`, v from index.html's app-v
//   meta). A new version is fetched completely before it becomes current
//   (`kee-meta` / current), so a page never mixes files of two versions.
// - A page keeps getting the files of the version it was served
//   (`clientV`), even if a newer one becomes current while it loads. The
//   previous version's cache is kept for that.
// - The file list is read from index.html (src/href attributes), so a new
//   script needs no change here.
// - API requests and other navigations (a PDF opened in a tab) never touch it.
// - Deploys: the cached page runs old code until its first sync, which sees
//   the new version (the server refuses its writes); app.js then reloads, and
//   reloadApp() asks this worker to finish the update first ('refresh').

const PREFIX = 'kee-shell-';
const ROOT = new URL('./', self.location).href;
const INDEX = ROOT;
const CURRENT = new URL('__current', ROOT).href;
const API = new URL('api/', ROOT).pathname;
const INDEX_HTML = new URL('index.html', ROOT).pathname;

const clientV = new Map(); // client id -> version of the page it was served

const metaV = html => (html.match(/<meta name="app-v" content="([^"]*)"/) || [])[1] || '';
const shellFiles = html => [...new Set([...html.matchAll(/\s(?:src|href)="([^"#:]+)"/g)]
  .map(m => new URL(m[1], ROOT).href))];

async function currentV() {
  const r = await (await caches.open('kee-meta')).match(CURRENT);
  return r ? r.text() : '';
}

async function fetchIndex() {
  const res = await fetch(INDEX, { cache: 'no-cache' });
  if (!res.ok) throw new Error('index ' + res.status);
  return res;
}

let updating = null;
function update() {
  updating ||= doUpdate().finally(() => { updating = null; });
  return updating;
}

async function doUpdate() {
  for (let tries = 0; tries < 2; tries++) {
    const res = await fetchIndex();
    const html = await res.clone().text();
    const v = metaV(html);
    if (!v) return; // a server that doesn't stamp its version: don't cache
    const cur = await currentV();
    if (v === cur) return;
    const name = PREFIX + v;
    await caches.delete(name); // a half-filled one from an earlier attempt
    const cache = await caches.open(name);
    await cache.put(INDEX, res);
    await Promise.all(shellFiles(html).map(async url => {
      const r = await fetch(url, { cache: 'no-cache' });
      if (!r.ok) throw new Error(url + ' ' + r.status);
      await cache.put(url, r);
    }));
    // A deploy between the page and its files would mix versions: check again.
    if (metaV(await (await fetchIndex()).text()) !== v) { await caches.delete(name); continue; }
    await (await caches.open('kee-meta')).put(CURRENT, new Response(v));
    for (const k of await caches.keys())
      if (k.startsWith(PREFIX) && k !== name && k !== PREFIX + cur) await caches.delete(k);
    return;
  }
}

self.addEventListener('install', e => {
  self.skipWaiting();
  e.waitUntil(update().catch(() => {}));
});

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin || url.pathname.startsWith(API)) return;
  const nav = req.mode === 'navigate';
  if (nav && url.href.split(/[?#]/)[0] !== ROOT && url.pathname !== INDEX_HTML) return;
  e.respondWith((async () => {
    let hit;
    try {
      const v = (!nav && clientV.get(e.clientId)) || await currentV();
      if (v) {
        hit = await (await caches.open(PREFIX + v)).match(nav ? INDEX : req, { ignoreSearch: nav });
        if (hit && nav && e.resultingClientId) clientV.set(e.resultingClientId, v);
      }
    } catch { /* cache unavailable: use the network */ }
    if (nav) e.waitUntil(update().catch(() => {}));
    return hit || fetch(req);
  })());
});

// reloadApp(): finish fetching the new version, then answer, so the reload
// gets the new code and not the cached old one.
self.addEventListener('message', e => {
  if (e.data !== 'refresh') return;
  e.waitUntil(update().catch(() => {}).then(() => e.source?.postMessage('refreshed')));
});
