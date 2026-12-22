/* Sahifa ilova qilib oʻrnatilganda server yoki internet oʻchiq boʻlsa ham ochiladi va nima boʻlganini aytadi.
   Bu yerda faqat sahifaning oʻzi (HTML, CSS, JS, shrift, belgi) turadi: matn, audio va API javoblari saqlanmaydi. */
"use strict";
const BOX = "ozbek-ovoz-1", PAGE = "/", FILES = /^\/static\/.+\.(?:css|js|woff2|png|svg|webmanifest)$/;

/* Yangi sahifa bilan birga uning fayllari ham olinadi, eski versiyalari oʻchiriladi */
async function keep(res) {
  const box = await caches.open(BOX), html = await res.clone().text();
  await box.put(PAGE, res);
  const wanted = [...new Set([...html.matchAll(/["'(](\/static\/[^"'()\s]+\?v=\w+)["')]/g)].map((m) => m[1]).filter((u) => FILES.test(u.split("?")[0])))];
  await Promise.all(wanted.map(async (u) => { if (!(await box.match(u))) await box.add(u).catch(() => {}); }));
  for (const req of await box.keys()) {
    const u = new URL(req.url);
    if (u.search.startsWith("?v=") && !wanted.includes(u.pathname + u.search)) await box.delete(req);
  }
}
self.addEventListener("install", (e) => {
  self.skipWaiting();
  e.waitUntil(fetch(PAGE).then((res) => (res.ok && !res.redirected ? keep(res) : null)).catch(() => {}));
});
self.addEventListener("activate", (e) => e.waitUntil((async () => {
  for (const name of await caches.keys()) if (name !== BOX) await caches.delete(name);
  await self.clients.claim();
})()));

async function open(e) {
  const old = async () => (await caches.open(BOX)).match(PAGE);
  try {
    const res = await fetch(e.request);
    if (res.status === 200 && !res.redirected) e.waitUntil(keep(res.clone()).catch(() => {}));
    return res.status >= 500 ? (await old()) || res : res;
  } catch (err) {
    const page = await old();
    if (page) return page;
    throw err;
  }
}
async function file(e, url) {
  const box = await caches.open(BOX), old = await box.match(e.request);
  if (old && url.search) return old;                                   // ?v= bilan: fayl oʻzgarsa, manzili ham oʻzgaradi
  try {
    const res = await fetch(e.request);
    if (res.status === 200) e.waitUntil(box.put(e.request, res.clone()));
    return res;
  } catch (err) {
    if (old) return old;
    throw err;
  }
}
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== self.location.origin) return;
  if (e.request.mode === "navigate") { if (url.pathname === PAGE) e.respondWith(open(e)); }
  else if (FILES.test(url.pathname)) e.respondWith(file(e, url));
});
