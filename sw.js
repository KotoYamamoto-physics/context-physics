/* オフラインで使えるようにするための Service Worker
   - ページ（HTML）は「ネット優先」：つながるときは常に最新を表示し、つながらないときは保存しておいたものを表示する。
   - アイコン・ライブラリ・フォントは「保存したものを先に表示し、裏で新しくする」。
   - 生徒用ページの分は最初に開いたときに保存する。教師用ページを開いたときは、教師用ページとPDF作成用ライブラリも保存する。
   このファイルを書き換えたときは VERSION を変えること（問題を追加しただけなら変えなくてよい）。 */
const VERSION = 'v1';
const CACHE = 'physics-' + VERSION;
const FONT_CACHE = 'physics-fonts';
const STUDENT = [
  './',
  'manifest.webmanifest',
  'icons/icon-32.png',
  'icons/icon-180.png',
  'icons/icon-192.png',
  'icons/icon-512.png',
];
const TEACHER = [
  'teacher/',
  'teacher/manifest.webmanifest',
  'icons/teacher-icon-32.png',
  'icons/teacher-icon-180.png',
  'icons/teacher-icon-192.png',
  'icons/teacher-icon-512.png',
  'lib/html2canvas.min.js',
  'lib/jspdf.umd.min.js',
];
const NET_TIMEOUT = 4000; // 教室の回線が遅いとき、これ以上待たずに保存したページを出す（ミリ秒）

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(STUDENT)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE && k !== FONT_CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

// 教師用ページから「教師用の分も保存して」と頼まれたとき
self.addEventListener('message', e => {
  if (e.data === 'cache-teacher') {
    e.waitUntil(caches.open(CACHE).then(c => Promise.all(TEACHER.map(u =>
      c.match(u).then(hit => hit || c.add(u).catch(() => {}))
    ))));
  }
});

function timeout(ms) {
  return new Promise((_, ng) => setTimeout(() => ng(new Error('timeout')), ms));
}

// ページ：ネット優先（遅すぎるときや、つながらないときは保存したもの）
async function page(req) {
  const c = await caches.open(CACHE);
  const net = fetch(req).then(res => {
    if (res.ok) c.put(new URL(req.url).pathname.replace(/index\.html$/, ''), res.clone());
    return res;
  });
  try {
    return await Promise.race([net, timeout(NET_TIMEOUT)]);
  } catch (err) {
    const key = new URL(req.url).pathname.replace(/index\.html$/, '');
    const hit = await c.match(key, { ignoreSearch: true });
    if (hit) { net.catch(() => {}); return hit; }
    return net; // 保存がなければネットの結果を待つ
  }
}

// それ以外：保存したものを先に返し、裏で新しくする
async function stale(req, name) {
  const c = await caches.open(name);
  const hit = await c.match(req, { ignoreSearch: name === CACHE });
  const net = fetch(req).then(res => {
    if (res.ok || res.type === 'opaque') c.put(req, res.clone());
    return res;
  });
  if (hit) { net.catch(() => {}); return hit; }
  return net;
}

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin === self.location.origin) {
    if (req.mode === 'navigate') e.respondWith(page(req));
    else e.respondWith(stale(req, CACHE));
  } else if (url.hostname === 'fonts.googleapis.com' || url.hostname === 'fonts.gstatic.com') {
    e.respondWith(stale(req, FONT_CACHE));
  }
});
