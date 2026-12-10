/* Judgeroom service worker {{ cache_version }}: keeps judging pages available offline. */
const VERSION = {{ cache_version_json|safe }};
const STATIC_CACHE = "jr-static-" + VERSION;
const PAGE_CACHE = "jr-pages-v1";
const PRECACHE = {{ precache_json|safe }};
const JUDGE_PAGE = /^\/f\/[^/]+\/judge\/(score\/[^/]+\/)?$/;
const BOARD_PAGE = /^\/f\/([^/]+)\/p\/([^/]+)\/$/;

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(STATIC_CACHE)
      .then((cache) => cache.addAll(PRECACHE))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((k) => k.startsWith("jr-static-") && k !== STATIC_CACHE).map((k) => caches.delete(k))
      ))
      .then(() => self.clients.claim())
  );
});

function pageKey(pathname) {
  return new Request(self.location.origin + pathname);
}

async function cachePage(pathname, response) {
  if (response && response.ok && response.type === "basic") {
    const cache = await caches.open(PAGE_CACHE);
    await cache.put(pageKey(pathname), response.clone());
  }
  return response;
}

async function fromCache(pathname) {
  const cache = await caches.open(PAGE_CACHE);
  return cache.match(pageKey(pathname), { ignoreVary: true, ignoreSearch: true });
}

async function offlinePage() {
  return (await caches.match("/offline/", { ignoreVary: true })) ||
    new Response("You are offline.", { status: 503, headers: { "Content-Type": "text/plain" } });
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (url.pathname.startsWith("/static/")) {
    event.respondWith(
      caches.match(request, { ignoreVary: true }).then((hit) => hit || fetch(request).then((res) => {
        if (res.ok) caches.open(STATIC_CACHE).then((c) => c.put(request, res.clone()));
        return res;
      }))
    );
    return;
  }

  if (request.mode !== "navigate") return;

  if (JUDGE_PAGE.test(url.pathname)) {
    event.respondWith(
      fetch(request)
        .then((res) => cachePage(url.pathname, res))
        .catch(async () => (await fromCache(url.pathname)) || offlinePage())
    );
    return;
  }

  const board = url.pathname.match(BOARD_PAGE);
  if (board) {
    event.respondWith(
      fetch(request).catch(async () =>
        (await fromCache("/f/" + board[1] + "/judge/score/" + decodeURIComponent(board[2]).toUpperCase() + "/")) ||
        offlinePage()
      )
    );
    return;
  }

  event.respondWith(fetch(request).catch(() => offlinePage()));
});

self.addEventListener("message", (event) => {
  const data = event.data || {};
  if (data.type === "warm" && Array.isArray(data.urls)) {
    event.waitUntil(Promise.all(data.urls.map((path) =>
      fetch(path, { credentials: "same-origin" })
        .then((res) => cachePage(new URL(path, self.location.origin).pathname, res))
        .catch(() => null)
    )));
  }
  if (data.type === "clear") {
    event.waitUntil(caches.delete(PAGE_CACHE));
  }
});
