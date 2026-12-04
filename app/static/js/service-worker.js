/*
 * Chess Arena — Service Worker (PWA).
 * Strategy:
 *   - Static assets (CSS/JS/pieces/sounds/icons): cache-first (versioned cache).
 *   - Page navigations: network-first; when offline → the cached /offline page (a playable local board).
 *   - NEVER cached: /api/*, /auth/*, /socket.io/*, /admin/*, avatars, POST requests (private/sensitive data).
 * The PWA cannot run the Python server: full offline play (AI, saving) is provided by the Desktop app.
 */
const VERSION = 'chess-arena-v1.0.0';
const STATIC_CACHE = `${VERSION}-static`;
const PRECACHE = [
  '/offline',
  '/static/css/main.css', '/static/css/board.css',
  '/static/js/app.js', '/static/js/chess-core.js', '/static/js/board.js', '/static/js/game-common.js', '/static/js/play-local.js',
  '/static/images/logo.svg', '/static/images/default-avatar.svg',
  '/static/icons/icon-192.png', '/static/icons/icon-512.png', '/static/icons/favicon.ico',
  '/static/sounds/move.wav', '/static/sounds/capture.wav', '/static/sounds/check.wav', '/static/sounds/game-end.wav',
  ...['classic', 'modern'].flatMap((set) => ['w', 'b'].flatMap((c) => ['K', 'Q', 'R', 'B', 'N', 'P'].map((p) => `/static/pieces/${set}/${c}${p}.svg`))),
];
const NEVER_CACHE = [/^\/api\//, /^\/auth\//, /^\/socket\.io\//, /^\/admin/, /^\/media\//, /^\/desktop\//];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(STATIC_CACHE).then((cache) => cache.addAll(PRECACHE)));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => !k.startsWith(VERSION)).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'SKIP_WAITING') self.skipWaiting();
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (NEVER_CACHE.some((re) => re.test(url.pathname))) return;

  if (req.mode === 'navigate') {
    // network-first; HTML pages are not stored (they may contain personal data)
    event.respondWith(fetch(req).catch(() => caches.match('/offline')));
    return;
  }
  if (url.pathname.startsWith('/static/')) {
    event.respondWith(caches.match(req, { ignoreSearch: true }).then((hit) => hit || fetch(req).then((res) => {
      if (res.ok) { const copy = res.clone(); caches.open(STATIC_CACHE).then((c) => c.put(req, copy)); }
      return res;
    })));
  }
});
