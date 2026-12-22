/* Ovoz studiyasi: matn varagʻi, ohanglar, ovoz tanlash, fondagi ish, natija va tarix. */
"use strict";

const STARTS = [
  { key: "reklama", name: "Reklama", about: "Chegirma eʼloni, diktor ovozida", voice: "@reklama_erkak", text: `[reklama] Diqqat! «Bahor» doʻkonlarida faqat shu hafta barcha kiyimlarga 30 foiz chegirma!
[pichirlab] Sizga bir sir aytaymi? Birinchi 100 ta xaridorga sovgʻa bor.
[hayajon] Shoshiling, aksiya yakshanbagacha!
[jiddiy] Manzil: Toshkent, Chilonzor tumani. Telefon: +998 90 123 45 67.` },
  { key: "video", name: "Video", about: "YouTube, Reels va TikTok uchun", voice: "Puck", text: `[xursand] Salom, doʻstlar! Bugun telefon batareyasini ikki baravar uzoq ishlatishning 5 ta oson usulini koʻrsataman.
Birinchisi juda oddiy: ekran yorugʻligini 50% ga tushiring.
[hayron] Beshinchisini esa koʻpchilik bilmaydi!
[kulib] Oxirigacha koʻring, yoʻqsa afsuslanasiz.` },
  { key: "dialog", name: "Dialog", about: "Ikki odam suhbati, har kimga oʻz ovozi", voice: "", text: `Ali: [xursand] Salom, Malika! Qalaysan?
Malika: [hayron] Ali? Seni koʻrmaganimga ancha boʻldi-ku!
Ali: [kulib] Ha, ishlar koʻp edi. [kulgi] Lekin endi boʻshman.
Malika: [mehribon] Unda bugun choyga kel, maza qilib gaplashamiz.` },
  { key: "hikoya", name: "Hikoya", about: "Ertak va audiokitob", voice: "Charon", text: `[hikoya] Qadim zamonda, togʻlar orasidagi kichik qishloqda bir chol yashagan ekan. [pauza 1s]
[sokin] Har tong u bogʻiga chiqib, daraxtlari bilan gaplashar ekan.
[qorqib] Bir kuni yarim tunda eshik taqillabdi...
[pichirlab] «Kim u?» deb soʻrabdi chol.` },
  { key: "multfilm", name: "Multfilm", about: "Bola va bobo gaplashadi", voice: "", text: `Bola: [xursand] Bobojon, qarang, qorbobo yasadim!
Bobo: [kulib] Voy, barakalla! [kulgi] Burni sabzidanmi?
Bola: [gamgin] Yoʻq... burnini quyon yeb qoʻydi.
Bobo: [mehribon] Mayli, bolam, oshxonada yana sabzi bor.` },
  { key: "tabrik", name: "Tabrik", about: "Tugʻilgan kun, bayram", voice: "Sulafat", text: `[mehribon] Aziz ustozim! Bugungi qutlugʻ kuningiz muborak boʻlsin.
[xursand] Sizga mustahkam sogʻlik, uzoq umr va oilaviy baxt tilayman!
[kulib] Shogirdlaringiz sizni juda yaxshi koʻradi.` },
  { key: "yangilik", name: "Yangilik", about: "Rasmiy diktor oʻqishi", voice: "Rasalgethi", text: `[jiddiy] Assalomu alaykum. Kunning asosiy xabarlari.
[jiddiy] Toshkentda yangi metro bekati ochildi. U kuniga 45 000 yoʻlovchiga xizmat koʻrsatadi.
[jiddiy] Ertaga havo ochiq, harorat 12–14 °C boʻladi.` },
  { key: "avtojavob", name: "Avtojavob", about: "Kompaniya telefoni uchun", voice: "Achernar", text: `[mehribon] Assalomu alaykum! «Bahor» kompaniyasiga qoʻngʻiroq qilganingiz uchun rahmat.
Buyurtma berish uchun 1 ni, yetkazib berish boʻyicha savollar uchun 2 ni bosing.
Operator bilan gaplashish uchun kutib turing.` },
];
const FILTERS = [
  ["Hammasi", () => true], ["Sevimli", (v) => S.stars.has(v.id)],
  ["Ayol", (v) => v.gender === "ayol"], ["Erkak", (v) => v.gender === "erkak"],
  ["Bola", (v) => v.gender === "bola" || /osmir/.test(v.id)], ["Keksa", (v) => /bobo|buvi/.test(v.id)],
  ["Reklama", (v) => v.tags.includes("reklama")], ["Hikoya", (v) => v.tags.includes("hikoya")],
  ["Multfilm", (v) => v.tags.includes("multfilm")], ["Yangilik", (v) => v.tags.includes("yangilik")],
];
const PAUSES = [["0,5 soniya", "[pauza 0.5s]"], ["1 soniya", "[pauza 1s]"], ["2 soniya", "[pauza 2s]"], ["3 soniya", "[pauza 3s]"]];
const DEFAULTS = { voice: "", tone: "", speed: 1, pitch: 0, seconds: 0, numbers: true, dialog: true, cast: {}, lexicon: [], music: null, musicVolume: 0.25 };
const THREADS = ["--cobalt", "--ishkor", "--anor", "--zafar"];
const TAG = /\[([^\[\]\n]{1,40})\]/g;
const LINE_HEAD = /^\s*(?:(?:\[[^\[\]\n]{1,40}\]\s*)*)(\p{L}[\p{L}\p{N}_ ʻʼ'’‘`-]{0,39}?)\s*:\s+/u;

const S = {
  set: { ...DEFAULTS }, voices: [], stars: new Set(), filter: 0, role: "", wholeText: false, tray: "",
  check: null, job: null, result: null, demo: null, mine: null, uploading: null, limit: null, ready: false, linesOpen: false,
};
const engine = () => (STATUS.engines.find((e) => e.available) || STATUS.engines[0]).name;
const text = () => $("#text").value;
const voiceOf = (id) => S.voices.find((v) => v.id === id);
const icon = (name) => `<svg class="i" aria-hidden="true"><use href="#i-${name}"/></svg>`;
const wide = window.matchMedia("(min-width: 1001px)");
const calmMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

/* ====================================================================== saqlash */
function save() {
  store("sozlama", JSON.stringify(S.set));
  store("sevimli", JSON.stringify([...S.stars]));
}
function load() {
  const read = (key, empty) => { try { return JSON.parse(store(key)) || empty; } catch (e) { return empty; } };
  const old = read("sozlama", {});
  for (const key of Object.keys(DEFAULTS)) if (old[key] !== undefined && typeof old[key] === typeof DEFAULTS[key]) S.set[key] = old[key];
  if (old.music && old.music.id) S.set.music = old.music;
  if (!Array.isArray(S.set.lexicon)) S.set.lexicon = [];
  S.stars = new Set(read("sevimli", []));
}

/* ====================================================================== soʻz va sonlar */
function duration(sec) {
  const s = Math.max(1, Math.round(sec));
  return s < 60 ? `${s} soniya` : `${Math.floor(s / 60)} daqiqa${s % 60 ? ` ${s % 60} soniya` : ""}`;
}
function clock(sec) {
  const s = Math.max(0, Math.floor(sec || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}
function hour(ts) {
  const d = new Date(ts * 1000);
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}
function day(ts) {
  const d = new Date(ts * 1000), now = new Date();
  const gap = Math.round((new Date(now.getFullYear(), now.getMonth(), now.getDate()) - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 864e5);
  if (gap === 0) return `bugun ${hour(ts)}`;
  if (gap === 1) return `kecha ${hour(ts)}`;
  return `${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")} ${hour(ts)}`;
}
const say = (message) => { $("#say").textContent = message; };

/* ====================================================================== matn varagʻi */
function put(insert, a, b, caret) {
  // execCommand: brauzerning «bekor qilish» tarixi saqlanib qoladi
  const ta = $("#text");
  ta.focus({ preventScroll: true });
  ta.setSelectionRange(a, b);
  if (!document.execCommand || !document.execCommand(insert ? "insertText" : "delete", false, insert)) ta.setRangeText(insert, a, b, "end");
  if (caret !== undefined) ta.setSelectionRange(caret, caret);
  onText();
}

function lineAt(pos) {
  const t = text();
  const from = t.lastIndexOf("\n", pos - 1) + 1;
  const to = t.indexOf("\n", pos);
  return [from, to < 0 ? t.length : to];
}

/* Qatorning ohangi: boshidagi ohang tegi almashtiriladi, boʻlmasa ism va ikki nuqtadan keyin qoʻyiladi. */
function toneLine(line, key) {
  const head = (LINE_HEAD.exec(line) || [""])[0];
  const rest = line.slice(head.length);
  const lead = rest.match(/^\s*/)[0];
  let body = rest.slice(lead.length);
  const m = body.match(/^\[([^\[\]\n]{1,40})\]\s*/);
  if (m && isTone(m[1])) body = body.slice(m[0].length);
  return head + lead + (key ? `[${key}] ` : "") + body;
}
const plain = (s) => s.toLowerCase().replace(/[ʻʼ'’‘`\s]/g, "");
function isTone(name) {
  const k = plain(name);
  return k === "oddiy" || Boolean(STATUS) && STATUS.emotions.emotions.some((e) => plain(e.key) === k || plain(e.label) === k);
}

function addTone(key) {
  if (S.wholeText) {
    S.set.tone = S.set.tone === key ? "" : key;
    save(); drawTools(); drawTray(); onText();
    return;
  }
  const ta = $("#text");
  const { selectionStart: a, selectionEnd: b } = ta;
  const t = text();
  const chosen = t.slice(a, b);
  if (chosen.trim() && !chosen.trim().includes("\n")) {
    const [from, to] = lineAt(a);
    const start = a + chosen.match(/^\s*/)[0].length;
    const end = b - chosen.match(/\s*$/)[0].length;
    const headEnd = from + (LINE_HEAD.exec(t.slice(from, to)) || [""])[0].length;
    if (t.slice(headEnd, start).replace(TAG, "").trim() || t.slice(end, to).trim()) {
      // gapning bir qismi: ohang shu yerda tugab, avvalgisi davom etadi
      const before = [...t.slice(from, start).matchAll(TAG)].map((m) => m[1]).filter(isTone).pop();
      const tail = t.slice(end, to).trim() ? ` [${before || "oddiy"}]` : "";
      const lead = start > from && !/\s$/.test(t.slice(from, start)) ? " " : "";
      put(`${lead}[${key || "oddiy"}] ${t.slice(start, end)}${tail}`, start, end);
      return;
    }
  }
  const from = lineAt(a)[0];
  const to = lineAt(chosen.trim() ? b - chosen.match(/\s*$/)[0].length : b)[1];
  const lines = t.slice(from, to).split("\n");
  const next = lines.map((l) => (l.trim() || lines.length === 1 ? toneLine(l, key) : l)).join("\n");
  const end = from + next.length;
  if (next !== t.slice(from, to)) put(next, from, to, chosen.trim() || !t.slice(from, to).trim() ? end : Math.min(end, Math.max(from, a + next.length - (to - from))));
}

function addSound(tag) {
  const ta = $("#text");
  const { selectionEnd: b } = ta;
  const t = text();
  const left = b > 0 && !/\s/.test(t[b - 1]) ? " " : "";
  const right = b < t.length && /\s/.test(t[b]) ? "" : " ";
  put(`${left}${tag}${right}`, b, b);
}

function addLoud() {
  const ta = $("#text");
  let { selectionStart: a, selectionEnd: b } = ta;
  const t = text();
  const inWord = (c) => c !== undefined && /[\p{L}\p{N}ʻʼ'’‘`-]/u.test(c);
  if (a === b) {
    while (inWord(t[a - 1])) a -= 1;
    while (inWord(t[b])) b += 1;
  }
  const word = t.slice(a, b);
  if (!/\p{L}/u.test(word)) { toast("Kursorni kuchli aytiladigan soʻzga qoʻying yoki soʻzni belgilang."); return; }
  const up = word.replace(TAG, "") !== word.replace(TAG, "").toLocaleUpperCase("uz");
  const out = word.split(/(\[[^\[\]\n]{1,40}\])/).map((x, i) => (i % 2 ? x : up ? x.toLocaleUpperCase("uz") : x.toLocaleLowerCase("uz"))).join("");
  put(out, a, b);
  ta.setSelectionRange(a, a + out.length);
}

let checkTimer = 0, checkRun = null, drawFrame = 0;
function onText() {
  const t = text();
  const n = t.length;
  store("draft", t);
  try { sessionStorage.setItem("ovoz.draft", t); } catch (e) { /* yopiq xotira */ }
  $("#starts").hidden = n > 0;
  if (n && hearing.includes("/misol-")) $("#preview").pause();       // tugmasi yashirindi, ovozi ham toʻxtasin
  $("#clear").hidden = !n;
  const count = $("#count");
  count.classList.toggle("over", S.ready && n > STATUS.max_chars);
  if (S.ready && n > STATUS.max_chars) count.textContent = `${fmtNum(n)} belgi. Koʻpi bilan ${fmtNum(STATUS.max_chars)} belgi boʻlsin.`;
  else if (!n) count.textContent = "Lotin yoki kirill, 20 000 belgigacha";
  else count.textContent = `${fmtNum(n)} belgi, ${S.set.seconds ? `${S.set.seconds} soniyaga sigʻdiriladi` : `taxminan ${duration((S.check && S.check.for === t ? S.check.seconds : n / 14.5 / S.set.speed))}`}`;
  cancelAnimationFrame(drawFrame);
  drawFrame = requestAnimationFrame(() => { grow(); drawMarks(); });
  clearTimeout(checkTimer);
  if (!n) { S.check = null; if (checkRun) checkRun.abort(); drawCheck(); drawWho(); }
  else if (S.ready) checkTimer = setTimeout(check, 450);
  if (S.textFault && (S.textFault === "empty" ? t.trim() : n <= STATUS.max_chars)) fault("");
  drawGo();
}

function grow() {
  const ta = $("#text");
  if (!CSS.supports || !CSS.supports("field-sizing", "content")) {
    const y = window.scrollY;
    ta.style.height = "auto";
    ta.style.height = `${ta.scrollHeight}px`;
    window.scrollTo(window.scrollX, y);
  } else ta.style.fieldSizing = "content";
}

function drawMarks() {
  const bad = new Set(((S.check && S.check.unknown) || []).map((u) => u.tag));
  const roles = new Map(((S.check && S.check.dialog && S.check.roles) || []).map((r, i) => [plain(r.name), i]));
  $("#marks").innerHTML = text().split("\n").map((line) => {
    let out = "", rest = line;
    const head = LINE_HEAD.exec(line);
    if (head && roles.has(plain(head[1]))) {
      const at = head[0].lastIndexOf(head[1]);
      out = paint(head[0].slice(0, at), bad) + `<mark class="name" style="--thread:var(${THREADS[roles.get(plain(head[1])) % 4]})">${esc(head[1])}</mark>` + esc(head[0].slice(at + head[1].length));
      rest = line.slice(head[0].length);
    }
    return out + paint(rest, bad);
  }).join("\n") + "\n";
}
function paint(part, bad) {
  let out = "", last = 0;
  for (const m of part.matchAll(/\[([^\[\]\n]{1,40})\]|<[^<>\n]{1,40}>/g)) {
    const angled = m[1] === undefined;                           // <qichqir>: faqat tushunarsizi belgilanadi
    const kind = bad.has(angled ? m[0] : `[${m[1].trim()}]`) ? "bad" : angled ? "" : isTone(m[1]) ? "tone" : "sound";
    if (!kind) continue;
    out += esc(part.slice(last, m.index)) + `<mark class="${kind}">${esc(m[0])}</mark>`;
    last = m.index + m[0].length;
  }
  return out + esc(part.slice(last));
}

/* ====================================================================== ohang, tovush, pauza */
function drawTools() {
  if (!STATUS) return;
  const tone = STATUS.emotions.emotions.find((e) => e.key === S.set.tone);
  $("#tone-label").textContent = tone ? tone.label : "Ohang";
  $$(".tool[data-tray]").forEach((b) => {
    b.setAttribute("aria-expanded", String(S.tray === b.dataset.tray));
    b.classList.toggle("on", b.dataset.tray === "tones" && Boolean(tone));
  });
  $("#tray").hidden = !S.tray;
  if (!S.tray && hearing && $$("#tray [data-hear]").some((b) => b.dataset.hear === hearing)) $("#preview").pause();
}
function drawTray() {
  const cell = (label, value, preview, on, kind) => `<div class="cell ${on ? "on" : ""}">${preview ? `<button type="button" class="hear" data-hear="${esc(preview)}" aria-label="${esc(label)}: namunani tinglash">${icon("play")}</button>` : ""}<button type="button" class="pick" data-${kind}="${esc(value)}" ${kind === "tone" && S.wholeText ? `aria-pressed="${on}"` : ""}>${esc(label)}</button></div>`;
  const box = $("#tray");
  if (S.tray === "tones") {
    box.innerHTML = `<div class="tray-top"><div class="choice"><label><input type="radio" name="where" value="here" ${S.wholeText ? "" : "checked"}><span>Shu gapga</span></label><label><input type="radio" name="where" value="all" ${S.wholeText ? "checked" : ""}><span>Butun matnga</span></label></div>
      <p>${S.wholeText ? "Ohang belgilanmagan hamma gap shu ohangda oʻqiladi." : "Kursor turgan qator yoki belgilangan soʻzlar shu ohangda oʻqiladi."}</p></div>
      <div class="cells">${cell("Oddiy", "", "", S.wholeText && !S.set.tone, "tone")}${STATUS.emotions.emotions.map((e) => cell(e.label, e.key, e.preview, S.wholeText && S.set.tone === e.key, "tone")).join("")}</div>`;
  } else if (S.tray === "sounds") {
    box.innerHTML = `<div class="tray-top"><p>Tovush kursor turgan joyda eshitiladi.</p></div><div class="cells">${STATUS.emotions.events.map((e) => cell(e.label, `[${e.write}]`, e.preview, false, "sound")).join("")}</div>`;
  } else if (S.tray === "pauses") {
    box.innerHTML = `<div class="tray-top"><p>Kursor turgan joyda jim turadi. Nuqta va boʻsh qatorda oʻzi ham qisqa toʻxtaydi.</p></div><div class="cells">${PAUSES.map(([l, t]) => cell(l, t, "", false, "sound")).join("")}</div>`;
  }
  drawHearing();
}
function closeTray() { S.tray = ""; drawTools(); }

function setupTools() {
  // tugma bosilganda matndagi kursor va telefon klaviaturasi joyida qoladi
  $("#tools").addEventListener("pointerdown", (e) => { if (e.target.closest("button")) e.preventDefault(); });
  $$(".tool[data-tray]").forEach((b) => b.addEventListener("click", () => {
    if (!S.ready) return;
    S.tray = S.tray === b.dataset.tray ? "" : b.dataset.tray;
    if (S.tray === "tones" && S.set.tone) S.wholeText = true;
    drawTools(); drawTray();
  }));
  $("#loud").addEventListener("click", addLoud);
  $("#tray").addEventListener("change", (e) => { if (e.target.name === "where") { S.wholeText = e.target.value === "all"; drawTray(); $(`#tray input[value="${e.target.value}"]`).focus(); } });
  $("#tray").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b || b.dataset.hear) return;
    if (b.dataset.tone !== undefined) addTone(b.dataset.tone);
    if (b.dataset.sound !== undefined) addSound(b.dataset.sound);
    if (!wide.matches && !S.wholeText) closeTray();
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && S.tray && !$("#sheet").open) { closeTray(); $("#text").focus(); } });
}

/* ====================================================================== qisqa namunalar (bitta pleyer) */
let hearing = "";
function hear(url) {
  const a = $("#preview");
  if (hearing === url) { a.pause(); return; }
  $("#audio").pause();
  hearing = url;
  a.src = url;
  a.play().catch((e) => { if (e.name !== "AbortError") { hearing = ""; drawHearing(); toast("Audio ochilmadi. Internetni tekshiring.", "error"); } });
  drawHearing();
}
function drawHearing() {
  if (hearing && !$$("[data-hear]").some((b) => b.dataset.hear === hearing)) $("#preview").pause();
  $$("[data-hear]").forEach((b) => {
    const on = b.dataset.hear === hearing;
    const use = $("use", b);
    if (use) use.setAttribute("href", on ? "#i-pause" : "#i-play");
    if (b.dataset.name) b.setAttribute("aria-label", on ? `${b.dataset.name}: toʻxtatish` : `${b.dataset.name}: tinglash`);
  });
}
function setupHearing() {
  const a = $("#preview");
  const off = () => { hearing = ""; drawHearing(); };
  a.addEventListener("ended", off);
  a.addEventListener("pause", () => { if (!a.ended) off(); });
  a.addEventListener("error", () => { if (hearing) { off(); toast("Audio ochilmadi. Internetni tekshiring.", "error"); } });
  document.addEventListener("click", (e) => { const b = e.target.closest("[data-hear]"); if (b && b.dataset.hear) hear(b.dataset.hear); });
}

/* ====================================================================== oldindan tekshirish */
function request() {
  const names = new Set(((S.check && S.check.roles) || []).map((r) => r.name));
  const cast = {};
  for (const [name, id] of Object.entries(S.set.cast)) if (voiceOf(id) && (names.has(name) || !S.check || S.check.for !== text())) cast[name] = id;
  const lexicon = {};
  for (const [from, to] of S.set.lexicon) if (from.trim() && to.trim()) lexicon[from.trim()] = to.trim();
  return {
    text: text(), engine: engine(), voice: S.set.voice || null, style: S.set.tone || null, speed: S.set.seconds ? 1 : S.set.speed, pitch: S.set.pitch,
    seconds: S.set.seconds || null, dialog: S.set.dialog ? null : false, speakers: cast, read_numbers: S.set.numbers, lexicon,
    music_id: S.set.music ? S.set.music.id : null, music_name: S.set.music ? S.set.music.name : "", music_volume: S.set.musicVolume,
  };
}
/* Tayyor audio hozirgi matn va sozlamalarga mosmi? */
function sameAs(res) {
  if (!res || !res.request) return false;
  const now = request();
  const flat = (v) => (v && typeof v === "object" ? JSON.stringify(Object.entries(v).sort()) : JSON.stringify(v));
  return Object.keys(now).every((k) => k === "music_name" || (k === "music_volume" && !now.music_id) || flat(now[k]) === flat(res.request[k]));
}

async function check() {
  const t = text();
  if (!t.trim() || t.length > STATUS.max_chars) { S.check = null; drawCheck(); return; }
  if (checkRun) checkRun.abort();
  checkRun = new AbortController();
  const base = S.result && !S.result.demo ? S.result.id : null;
  try {
    const got = await api("/api/check", { json: { ...request(), base }, signal: checkRun.signal });
    if (text() !== t) return;
    const names = (got.roles || []).map((r) => r.name).join();
    const before = ((S.check && S.check.roles) || []).map((r) => r.name).join();
    S.check = { ...got, for: t };
    S.limit = got.limit;
    if (names !== before && Object.keys(S.set.cast).length) { check(); return; }      // saqlangan rollar endi hisobga olinadi
    if (S.role && !got.roles.some((r) => r.name === S.role)) { S.role = ""; drawVoices(); }
    drawCheck(); drawMarks(); onCount(); drawGo(); drawWho();
  } catch (e) { /* tekshiruv yordamchi: internet uzilsa, yozishga xalaqit bermaydi */ }
}
function onCount() {
  const t = text();
  if (t && t.length <= STATUS.max_chars && !S.set.seconds && S.check.seconds) $("#count").textContent = `${fmtNum(t.length)} belgi, taxminan ${duration(S.check.seconds)}`;
}

function drawCheck() {
  const c = S.check;
  const cast = $("#cast");
  cast.hidden = !(c && c.dialog && c.roles.length);
  const at = document.activeElement && document.activeElement.dataset.role;
  if (!cast.hidden) {
    cast.innerHTML = c.roles.map((r, i) => {
      const v = voiceOf(r.voice);
      return `<button type="button" class="role" data-role="${esc(r.name)}" style="--thread:var(${THREADS[i % 4]})" aria-label="${esc(r.name)}: ovozi ${esc(v ? v.name : r.voice)}, almashtirish"><b>${esc(r.name)}</b><span>${esc(v ? v.name : r.voice)}</span></button>`;
    }).join("");
    if (at) focusRole(at);
  }
  const box = $("#advice");
  const parts = [];
  if (c) {
    c.unknown.slice(0, 5).forEach((u, i) => parts.push(`<div class="tip"><p>${u.suggest ? `<b>${esc(u.tag)}</b> tushunarsiz. <b>[${esc(u.suggest)}]</b> boʻlsa kerak.` : `<b>${esc(u.tag)}</b> tushunarsiz, oʻqilmaydi.`}</p>${u.suggest ? `<button type="button" class="btn secondary small" data-fix="${i}">Tuzatish</button>` : `<button type="button" class="btn secondary small" data-drop="${i}">Oʻchirish</button>`}</div>`));
    if (c.changes.length) {
      parts.push(`<details class="reads" ${S.readsOpen ? "open" : ""}><summary>Qanday oʻqiladi: ${c.changes.length} ta son va qisqartma</summary><ul>${c.changes.map((x) => `<li><b>${esc(x.from)}</b><span>${esc(x.to)}</span><button type="button" class="icon" data-say="${esc(x.from)}" data-as="${esc(x.to)}" aria-label="${esc(x.from)}: boshqacha oʻqitish">${icon("edit")}</button></li>`).join("")}</ul></details>`);
    }
  }
  box.hidden = !parts.length;
  box.innerHTML = parts.join("");
  drawWho();
}

function setupCheck() {
  $("#cast").addEventListener("click", (e) => { const b = e.target.closest("[data-role]"); if (b) openPanel("voices", b.dataset.role); });
  $("#advice").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.fix !== undefined || b.dataset.drop !== undefined) {
      const u = S.check.unknown[Number(b.dataset.fix ?? b.dataset.drop)];
      const m = [...text().matchAll(TAG)].find((x) => `[${x[1].trim()}]` === u.tag);
      const at = m ? m.index : text().indexOf(u.tag);            // <qichqir> kabi burchak qavsli belgi ham boʻladi
      let end = at + (m ? m[0] : u.tag).length;
      if (!u.suggest && text()[end] === " " && /(^|\s)$/.test(text().slice(0, at))) end += 1;    // ikkita boʻsh joy qolmasin
      if (at >= 0) put(u.suggest ? `[${u.suggest}]` : "", at, end);
    } else if (b.dataset.say) {
      if (!S.set.lexicon.some(([from]) => from === b.dataset.say)) S.set.lexicon.push([b.dataset.say, b.dataset.as]);
      drawLexicon();
      openPanel("settings");
      const row = $$("#lexicon li")[S.set.lexicon.findIndex(([from]) => from === b.dataset.say)];
      if (row) { row.scrollIntoView({ block: "center" }); const input = $$("input", row)[1]; input.focus(); input.select(); }
      changed();
    }
  });
  $("#advice").addEventListener("toggle", (e) => { if (e.target.matches(".reads")) S.readsOpen = e.target.open; }, true);
}

/* ====================================================================== ovoz tanlash */
function drawVoices() {
  $("#filters").innerHTML = FILTERS.map(([name], i) => `<button type="button" data-filter="${i}" aria-pressed="${i === S.filter}">${name}</button>`).join("");
  const now = S.role ? roleVoice(S.role) : S.set.voice;
  const list = S.voices.filter(FILTERS[S.filter][1]);
  $("#for-role").hidden = !S.role;
  $("#for-role").innerHTML = S.role ? `<b>${esc(S.role)}</b> uchun ovoz tanlang` : "";
  $("#voices").innerHTML = list.length ? list.map((v) => `<li class="voice ${v.id === now ? "on" : ""}">
      <button type="button" class="icon hear" ${v.preview ? `data-hear="${esc(v.preview)}" data-name="${esc(v.name)}" aria-label="${esc(v.name)}: tinglash"` : `disabled aria-label="${esc(v.name)}: namunasi yoʻq"`}>${icon("play")}</button>
      <button type="button" class="take-it" data-voice="${esc(v.id)}" aria-pressed="${v.id === now}"><b>${esc(v.name)}</b><span>${esc(describe(v))}</span></button>
      <button type="button" class="icon star" data-star="${esc(v.id)}" aria-pressed="${S.stars.has(v.id)}" aria-label="${esc(v.name)}: sevimli">${icon("star")}</button></li>`).join("")
    : `<li class="none">Yulduzchani bosing, yoqqan ovozlar shu yerda yigʻiladi.</li>`;
  drawHearing();
}
function describe(v) {
  const who = { ayol: "ayol", erkak: "erkak", bola: "" }[v.gender] || "";
  return [who, v.note, v.tone && v.tone !== "oʻrta" && !v.note.includes(v.tone) ? `${v.tone} ovoz` : ""].filter(Boolean).join(", ");
}
function roleVoice(name) {
  const r = ((S.check && S.check.roles) || []).find((x) => x.name === name);
  return S.set.cast[name] || (r ? r.voice : "");
}
function focusRole(name) { const b = $$("#cast [data-role]").find((x) => x.dataset.role === name); if (b) b.focus({ preventScroll: true }); }
function pickVoice(id) {
  const role = S.role;
  if (S.role) S.set.cast[S.role] = id;
  else S.set.voice = id;
  changed();
  drawWho();
  $$(".voice").forEach((li) => {
    const b = $("[data-voice]", li);
    if (!b) return;
    li.classList.toggle("on", b.dataset.voice === id);
    b.setAttribute("aria-pressed", String(b.dataset.voice === id));
  });
  if ($("#sheet").open) closeSheet();
  else if (S.role) { S.role = ""; drawVoices(); }
  if (role && document.activeElement === document.body) focusRole(role);
}
function mark(id) {
  // Har bir ovozning oʻz naqshi: roʻyxatda ismdan tashqari koʻz ham taniydi
  let h = 7;
  for (const c of id) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  const bars = [0, 1, 2, 3, 4].map((i) => { const p = 10 + ((h >>> (i * 4)) & 15) * 1.6; return `<rect x="${2 + i * 7}" y="${(38 - p) / 2}" width="4.600" height="${p}" rx="2.300" fill="var(${THREADS[(h >>> (i * 3)) % 3]})"/>`; });
  return `<svg viewBox="0 0 34 38" aria-hidden="true">${bars.join("")}</svg>`;
}
function drawWho() {
  const roles = S.check && S.check.dialog ? S.check.roles : [];
  const v = voiceOf(roles.length ? roles[0].voice : S.set.voice);
  if (roles.length > 1) {
    $("#who-name").textContent = `${roles.length} ta ovoz`;
    $("#who-note").textContent = roles.map((r) => r.name).join(", ");
    $("#who-mark").innerHTML = mark(roles.map((r) => r.voice).join());
  } else if (v) {
    $("#who-name").textContent = v.name;
    $("#who-note").textContent = describe(v);
    $("#who-mark").innerHTML = mark(v.id);
  }
}

function setupVoices() {
  $("#filters").addEventListener("click", (e) => {
    const b = e.target.closest("[data-filter]");
    if (!b) return;
    S.filter = Number(b.dataset.filter);
    const x = $("#filters").scrollLeft;
    drawVoices();
    $("#filters").scrollLeft = x;
    $(`[data-filter="${S.filter}"]`).focus({ preventScroll: true });
    $("#voices-tab").scrollTop = 0;
  });
  $("#voices").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.voice) pickVoice(b.dataset.voice);
    if (b.dataset.star) {
      if (S.stars.has(b.dataset.star)) S.stars.delete(b.dataset.star); else S.stars.add(b.dataset.star);
      b.setAttribute("aria-pressed", String(S.stars.has(b.dataset.star)));
      save();
    }
  });
  $("#open-voices").addEventListener("click", () => {
    const roles = S.check && S.check.dialog ? S.check.roles : [];
    openPanel("voices", roles.length ? roles[0].name : "");
  });
}

/* Panel kompyuterda yonda turadi, telefonda pastdan chiqadi: ikkalasida bitta element. */
function openPanel(tab, role = "") {
  S.role = tab === "voices" ? role : "";
  showTab(tab);
  drawVoices();
  const sheet = $("#sheet");
  if (wide.matches) {
    const box = $("#panel");
    if (tab === "voices") { const on = $(".voice.on", box); if (on) on.scrollIntoView({ block: "nearest" }); }
    ($(tab === "voices" ? ".voice.on .take-it" : "#speed", box) || $("#tab-voices")).focus({ preventScroll: true });
    return;
  }
  sheet.append($("#panel"));
  if (!sheet.open) sheet.showModal();
  const on = tab === "voices" && $(".voice.on", sheet);
  if (on) on.scrollIntoView({ block: "center" });
}
function closeSheet() { if ($("#sheet").open) $("#sheet").close(); }
function showTab(tab) {
  for (const name of ["voices", "settings"]) {
    const on = name === tab;
    $(`#tab-${name}`).setAttribute("aria-selected", String(on));
    $(`#tab-${name}`).tabIndex = on ? 0 : -1;
    $(`#${name}-tab`).hidden = !on;
  }
}
function setupPanel() {
  const place = () => { if (wide.matches) { closeSheet(); $("#dock").append($("#panel")); } };
  wide.addEventListener("change", place);
  for (const name of ["voices", "settings"]) {
    $(`#tab-${name}`).addEventListener("click", () => { if (name === "settings" && S.role) { S.role = ""; drawVoices(); } showTab(name); });
    $(`#tab-${name}`).addEventListener("keydown", (e) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      const other = name === "voices" ? "settings" : "voices";
      showTab(other); $(`#tab-${other}`).focus();
    });
  }
  const sheet = $("#sheet");
  if (!sheet.showModal) {                                    // iPhone, iOS 15.0-15.3
    sheet.showModal = () => { sheet.open = true; sheet.setAttribute("open", ""); };
    sheet.close = () => { sheet.open = false; sheet.removeAttribute("open"); sheet.dispatchEvent(new Event("close")); };
  }
  $("#sheet-close").addEventListener("click", closeSheet);
  sheet.addEventListener("click", (e) => { if (e.target === sheet) closeSheet(); });
  sheet.addEventListener("close", () => { S.role = ""; $("#preview").pause(); document.body.append($("#toast")); });
  $("#open-settings").addEventListener("click", () => openPanel("settings"));
}

/* ====================================================================== sozlamalar */
function changed() { save(); drawSettings(); onText(); if (S.ready) { clearTimeout(checkTimer); checkTimer = setTimeout(check, 120); } }
function fill(range) { range.style.setProperty("--at", `${((range.value - range.min) / (range.max - range.min)) * 100}%`); }
function drawSettings() {
  const s = S.set;
  const num = (v, d) => v.toFixed(d).replace(".", ",");
  $("#speed").value = String(s.speed); fill($("#speed"));
  $("#speed").disabled = Boolean(s.seconds);
  $("#speed-note").hidden = !s.seconds;
  $("#speed-out").textContent = s.seconds ? "" : s.speed === 1 ? "asl holicha" : `${num(s.speed, 2)}×`;
  $("#pitch").value = String(s.pitch); fill($("#pitch"));
  $("#pitch-out").textContent = s.pitch === 0 ? "asl holicha" : s.pitch < 0 ? `yoʻgʻonroq, ${num(-s.pitch, 1)}` : `ingichkaroq, ${num(s.pitch, 1)}`;
  const quick = [0, 15, 30, 60].includes(s.seconds) && !S.ownLength;
  $(`#length input[value="${quick ? s.seconds : "own"}"]`).checked = true;
  $("#own-length").hidden = quick;
  if (!quick && document.activeElement !== $("#seconds")) $("#seconds").value = s.seconds || "";
  $("#music").hidden = $("#music-level").hidden = !s.music;
  $("#music-add").hidden = Boolean(s.music);
  $("#music-name").textContent = s.music ? s.music.name : "";
  $("#music-volume").value = String(s.musicVolume); fill($("#music-volume"));
  $("#music-volume-out").textContent = `${Math.round(s.musicVolume * 100)}%`;
  $("#numbers").checked = s.numbers;
  $("#dialog").checked = s.dialog;
  const own = s.speed !== 1 || s.pitch !== 0 || s.seconds || s.music || !s.numbers || !s.dialog || s.lexicon.length;
  $("#open-settings").classList.toggle("on", Boolean(own));
  $("#reset").hidden = !own;
}
function drawLexicon() {
  $("#lexicon").innerHTML = S.set.lexicon.map(([from, to], i) => `<li><input type="text" data-i="${i}" data-k="0" value="${esc(from)}" maxlength="80" placeholder="Yozilishi" aria-label="Yozilishi"><input type="text" data-i="${i}" data-k="1" value="${esc(to)}" maxlength="110" placeholder="Oʻqilishi" aria-label="Oʻqilishi"><button type="button" class="icon" data-del="${i}" aria-label="${esc(from || "Soʻz")}: oʻchirish">${icon("close")}</button></li>`).join("");
}
function setupSettings() {
  const live = (id, key) => $(id).addEventListener("input", () => { S.set[key] = Number($(id).value); changed(); });
  live("#speed", "speed"); live("#pitch", "pitch"); live("#music-volume", "musicVolume");
  $$("#settings-tab input[type=range]").forEach((r) => {
    let was = r.value;
    r.addEventListener("pointerdown", () => { was = r.value; });
    r.addEventListener("pointercancel", () => { if (r.value !== was) { r.value = was; r.dispatchEvent(new Event("input")); } });
  });
  $("#length").addEventListener("change", (e) => {
    S.ownLength = e.target.value === "own";
    S.set.seconds = S.ownLength ? S.set.seconds || Math.round((S.check && S.check.seconds) || 20) : Number(e.target.value);
    changed();
    if (S.ownLength) $("#seconds").focus();
  });
  $("#seconds").addEventListener("input", () => { const n = Math.round(Number($("#seconds").value)); if (n >= 2 && n <= 900) { S.set.seconds = n; changed(); } });
  $("#seconds").addEventListener("change", () => { S.set.seconds = Math.min(900, Math.max(2, Math.round(Number($("#seconds").value)) || S.set.seconds)); $("#seconds").value = S.set.seconds; changed(); });
  $("#numbers").addEventListener("change", (e) => { S.set.numbers = e.target.checked; changed(); });
  $("#dialog").addEventListener("change", (e) => { S.set.dialog = e.target.checked; changed(); });
  $("#lexicon").addEventListener("input", (e) => { S.set.lexicon[e.target.dataset.i][e.target.dataset.k] = e.target.value; changed(); });
  $("#lexicon").addEventListener("click", (e) => { const b = e.target.closest("[data-del]"); if (b) { S.set.lexicon.splice(Number(b.dataset.del), 1); drawLexicon(); changed(); $("#lexicon-add").focus(); } });
  $("#lexicon-add").addEventListener("click", () => {
    if (S.set.lexicon.length >= 100) { toast("Lugʻatga 100 tagacha soʻz sigʻadi."); return; }
    if (!S.set.lexicon.some(([a, b]) => !a && !b)) S.set.lexicon.push(["", ""]);
    drawLexicon(); changed();
    $("#lexicon li:last-child input").focus();
  });
  $("#music-add").addEventListener("click", () => $("#music-file").click());
  $("#music-file").addEventListener("change", (e) => { const f = e.target.files[0]; e.target.value = ""; if (f) addMusic(f); });
  $("#music-remove").addEventListener("click", () => { S.set.music = null; changed(); $("#music-add").focus(); });
  $("#reset").addEventListener("click", () => {
    const { voice, tone, cast } = S.set;
    const before = JSON.stringify(S.set);
    S.set = { ...structuredCloneSafe(DEFAULTS), voice, tone, cast };
    S.ownLength = false;
    drawLexicon(); changed();
    toast("Sozlamalar asliga qaytdi.", "info", 6000, { label: "Qaytarish", run: () => { S.set = JSON.parse(before); drawLexicon(); changed(); } });
  });
}
const structuredCloneSafe = (x) => JSON.parse(JSON.stringify(x));

async function upload(path, file) {
  const form = new FormData();
  form.append("file", file);
  return api(path, { method: "POST", body: form });
}
function addMusic(file) {
  if (file.size > 30 * 1024 * 1024) { toast("Musiqa fayli juda katta: 30 MB dan oshmasin.", "error"); return; }
  const button = $("#music-add span");
  button.textContent = "Musiqa yuklanyapti…";
  $("#music-add").disabled = true;
  S.uploading = upload("/api/music", file).then((got) => {
    S.set.music = { id: got.music_id, name: got.name };
    say("Musiqa qoʻshildi");
  }).catch((e) => { toast(e.message, "error", 6000); }).finally(() => {
    S.uploading = null;
    button.textContent = "Musiqa qoʻshish";
    $("#music-add").disabled = false;
    changed();
  });
}

/* ====================================================================== matnni almashtirish: doim qaytarsa boʻladi */
function replaceText(next, set, message) {
  const before = { text: text(), set: JSON.stringify(S.set) };
  if (set) { S.set = { ...S.set, ...set }; S.ownLength = false; drawLexicon(); }
  $("#text").value = next;
  S.check = null; S.role = "";
  save(); drawSettings(); drawTools(); drawCheck(); onText();
  clearTimeout(checkTimer); check();
  if (message) {
    toast(message, "info", 6000, before.text.trim() ? { label: "Qaytarish", run: () => { S.set = JSON.parse(before.set); replaceText(before.text); drawVoices(); } } : null);
  }
  if (S.voices.length) drawVoices();
}
async function openFile(file) {
  if (file.size > 10 * 1024 * 1024) { toast("Fayl juda katta: 10 MB dan oshmasin.", "error"); return; }
  toast("Fayl ochilyapti…", "info", 120000);
  try {
    const got = await upload("/api/document", file);
    replaceText(got.text, null, got.cut ? "Fayl ochildi. Uzun boʻlgani uchun oxiri kesildi." : "Fayldagi matn ochildi.");
  } catch (e) { toast(e.message, "error", 7000); }
}
/* Namuna matnlar. Har birining tayyor audiosi bor: uni eshitish uchun hech narsa kutilmaydi. */
function drawStarts() {
  const ready = (STATUS && STATUS.examples) || {};
  $("#start-row").innerHTML = STARTS.map((s, i) => {
    const play = ready[s.key] ? `<button type="button" class="hear" data-hear="${esc(ready[s.key])}" data-name="${esc(s.name)}" aria-label="${esc(s.name)}: tinglash">${icon("play")}</button>` : "";
    return `<div class="start-cell"><button type="button" class="start" data-start="${i}"><b>${esc(s.name)}</b><span>${esc(s.about)}</span></button>${play}</div>`;
  }).join("");
}
function setupText() {
  const ta = $("#text");
  ta.addEventListener("input", onText);
  ta.addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); go(); } });
  ta.addEventListener("dragover", (e) => { if ([...e.dataTransfer.items].some((i) => i.kind === "file")) e.preventDefault(); });
  ta.addEventListener("drop", (e) => { const f = e.dataTransfer.files[0]; if (f) { e.preventDefault(); openFile(f); } });
  drawStarts();
  $("#start-row").addEventListener("click", (e) => {
    const b = e.target.closest("[data-start]");
    if (!b) return;
    const s = STARTS[Number(b.dataset.start)];
    replaceText(s.text, { voice: s.voice || S.set.voice, tone: "", cast: {} });
    window.scrollTo({ top: 0 });
  });
  $("#clear").addEventListener("click", () => { replaceText("", { tone: "", cast: {} }, "Matn tozalandi."); if (wide.matches) ta.focus(); });
  $("#open-file").addEventListener("click", () => $("#file").click());
  $("#file").addEventListener("change", (e) => { const f = e.target.files[0]; e.target.value = ""; if (f) openFile(f); });
  let timer = 0;
  window.addEventListener("resize", () => { clearTimeout(timer); timer = setTimeout(() => { grow(); redraw(); }, 120); });
}

/* ====================================================================== asosiy tugma va fondagi ish */
function fault(message, calm = false) {
  const box = $("#fault");
  box.hidden = !message;
  box.classList.toggle("calm", calm);
  $("p", box).textContent = message || "";
  S.textFault = "";
}
function drawGo() {
  const b = $("#go"), label = $("#go-label"), job = S.job;
  $("#stop").hidden = !job;
  $("#open-voices").hidden = Boolean(job);
  b.classList.toggle("working", Boolean(job));
  if (job) {
    b.disabled = true;
    b.classList.remove("again");
    const p = progress(job);
    $("#go-fill").style.width = `${p * 100}%`;
    label.textContent = job.state === "starting" ? "Boshlanyapti" : job.state === "queued" ? (job.ahead ? `Navbatda: ${job.ahead + 1}-oʻrin` : "Navbatda") : job.state === "mixing" ? "Yigʻilyapti" : `Oʻqilyapti, ${Math.round(p * 100)}%`;
    document.title = `${Math.round(p * 100)}% Oʻzbek Ovoz`;
    return;
  }
  $("#go-fill").style.width = "0";
  if (!document.hidden) document.title = TITLE;
  b.disabled = !S.ready;
  const same = S.ready && S.result && !S.result.demo && text().trim() && sameAs(S.result);
  b.classList.toggle("again", Boolean(same));
  label.textContent = same ? "Boshqacha oʻqish" : "Ovozlashtirish";
  drawStale(same);
}
/* Audio tayyor boʻlgach matn yoki sozlama oʻzgarsa: eskisini yangisi deb yuklab olib qoʻymaslik uchun */
function drawStale(same) {
  if (same) S.matched = S.result.id;
  const old = !same && S.ready && S.result && S.matched === S.result.id && text().trim();
  const say = old ? `${text() === S.result.request.text ? "Sozlama" : "Matn"} oʻzgardi, bu audio esa eskisi. Yangilash uchun «Ovozlashtirish»ni bosing.` : "";
  if ($("#stale").textContent !== say) $("#stale").textContent = say;
}
const TITLE = document.title;
function progress(job) {
  // Server foizi sakrab oʻsadi (soʻrovlar katta), orasini kutilgan vaqt toʻldiradi
  if (job.state === "queued" || job.state === "starting") return 0;
  const t = (Date.now() - job.seen) / 1000 + (job.elapsed || 0);
  const soft = 0.94 * (1 - Math.exp((-1.9 * t) / Math.max(job.eta || 10, 4)));
  job.shown = Math.max(job.shown || 0, Math.min(0.97, Math.max(job.progress || 0, soft)));
  return job.shown;
}

async function go() {
  if (S.job || !S.ready) return;
  const t = text();
  if (!t.trim()) { fault("Avval matn yozing yoki namunalardan birini tanlang.", true); S.textFault = "empty"; $("#text").focus(); return; }
  if (t.length > STATUS.max_chars) { fault(`Matn ${fmtNum(t.length)} belgi, koʻpi bilan ${fmtNum(STATUS.max_chars)} belgi boʻlsin. Matnni qismlarga boʻlib oʻqiting.`); S.textFault = "long"; return; }
  const again = S.result && !S.result.demo && sameAs(S.result);
  await run(null, again ? ["*"] : [], again ? S.result.id : S.partial || (S.result && !S.result.demo ? S.result.id : null));
}

async function run(req, redo, base) {
  fault("");
  closeTray(); closeSheet();
  $("#text").blur();
  $("#preview").pause(); $("#audio").pause();
  const mine = S.job = { state: "starting", seen: Date.now(), elapsed: 0, eta: 10, title: headline(req && req.text ? req.text : text()) };
  weave();
  try {
    if (S.uploading) await S.uploading;
    if (mine.stopped) return;
    const job = await api("/api/jobs", { json: { ...(req || request()), base, redo } });
    if (mine.stopped) { api(`/api/jobs/${job.id}`, { method: "DELETE" }).catch(() => {}); return; }
    follow(job);
  } catch (e) {
    if (mine.stopped) return;
    S.job = null;
    restoreResult();
    fault(e.code === "offline" ? "Internet uzildi. Matningiz saqlangan. Ulanib, qayta bosing." : e.message);
  }
}

function follow(job) {
  const old = S.job || {};
  S.job = { ...job, seen: Date.now(), shown: old.id === job.id ? old.shown : 0 };
  store("ish", job.id);
  weave();
  clearTimeout(S.poll);
  S.poll = setTimeout(poll, 500);
  tickJob();
}
function tickJob() {
  clearInterval(S.ticker);
  S.ticker = setInterval(() => { if (!S.job) { clearInterval(S.ticker); return; } drawGo(); drawWait(); redraw(); }, 250);
}
async function poll() {
  const id = S.job && S.job.id;
  if (!id) return;
  try {
    const job = await api(`/api/jobs/${id}`);
    if (!S.job || S.job.id !== id) return;
    fault("");
    S.pollFails = 0;
    if (job.state === "done") { finish(job); return; }
    if (job.state === "error" || job.state === "stopped") { fail(job); return; }
    S.job = { ...job, seen: Date.now(), shown: S.job.shown };
    drawGo();
  } catch (e) {
    if (!S.job || S.job.id !== id) return;
    if (e.status === 404) { S.job = null; store("ish", ""); restoreResult(); fault("Server yangilandi. Matningiz saqlangan: qayta bosing."); return; }
    S.pollFails = (S.pollFails || 0) + 1;
    if (S.pollFails > 1) fault("Internet uzildi. Ovoz serverda tayyorlanyapti, ulanishingiz bilan shu yerda chiqadi.", true);
  }
  S.poll = setTimeout(poll, S.pollFails ? Math.min(8000, 1500 * S.pollFails) : 900);
}
function finish(job) {
  S.job = null;
  S.partial = null;
  store("ish", "");
  if (!job.result) { restoreResult(); fault("Audio saqlanmadi. Qayta bosing."); return; }
  showResult(job.result);
  say(`Ovoz tayyor, ${duration(job.result.duration)}`);
  if (document.hidden) document.title = "Tayyor! Oʻzbek Ovoz";
  if (document.activeElement !== $("#text")) reveal();
  else toast("Ovoz tayyor.", "info", 6000, { label: "Koʻrish", run: () => { $("#text").blur(); reveal(); } });
  loadMine();
  check();
}
function fail(job) {
  S.job = null;
  store("ish", "");
  const saved = job.saved || 0;
  if (saved) S.partial = job.id;
  restoreResult();
  if (job.restarted) { fault(`Server yangilandi. ${saved} ta gap tayyor: «Ovozlashtirish»ni bossangiz, qolganidan davom etadi.`); return; }
  if (job.state === "stopped") { toast(saved ? `Toʻxtatildi. Tayyor boʻlgan ${saved} ta gap saqlandi.` : "Toʻxtatildi."); return; }
  const e = job.error || { text: "Kutilmagan xato. Qayta bosing." };
  fault(e.text + (saved ? ` ${saved} ta gap tayyor, davom ettirsangiz qayta oʻqilmaydi.` : ""));
}
async function stopJob() {
  const job = S.job;
  if (!job) return;
  if (!job.id) { job.stopped = true; S.job = null; restoreResult(); return; }
  $("#stop").disabled = true;
  try {
    const got = await api(`/api/jobs/${job.id}`, { method: "DELETE" });
    clearTimeout(S.poll);
    if (got.state === "done") finish(got); else fail(got);
  } catch (e) { fault(e.message); } finally { $("#stop").disabled = false; }
}
function setupGo() {
  $("#go").addEventListener("click", go);
  $("#stop").addEventListener("click", stopJob);
  $("#fault button").addEventListener("click", () => { fault(""); $("#go").focus(); });
  document.addEventListener("visibilitychange", () => { if (!document.hidden) { if (S.job && S.job.id) { clearTimeout(S.poll); poll(); } else document.title = TITLE; } });
  window.addEventListener("online", () => { if (S.job && S.job.id) { clearTimeout(S.poll); poll(); } if (S.ready && text() && (!S.check || S.check.for !== text())) check(); });
}

/* ====================================================================== natija */
function reveal() {
  const box = $("#result").getBoundingClientRect();
  const floor = window.innerHeight - (wide.matches ? 0 : 90);
  if (box.top < 60 || box.top + 330 > floor) $("#result").scrollIntoView({ behavior: calmMotion.matches ? "auto" : "smooth", block: "start" });
}
function weave() {
  // Kutish paytida: hali rangsiz iplar chapdan oʻngga boʻyaladi
  const box = $("#result");
  const first = box.hidden || !box.classList.contains("weaving");
  box.hidden = false;
  box.classList.add("weaving");
  box.classList.remove("demo");
  $("#play").disabled = true;
  if (first) $("#result-title").textContent = S.job.title || headline(text());
  drawWait();
  $("#caption").textContent = "";
  drawGo(); redraw();
  if (first) reveal();
}
function drawWait() {
  const job = S.job, left = (job.eta || 0) - (job.elapsed || 0) - (Date.now() - job.seen) / 1000;
  const said = !job.eta || !job.id ? "Tayyorlanyapti" : `${left > 3 ? `Taxminan ${duration(left)}da tayyor boʻladi.` : "Yana biroz qoldi."} Sahifani yopsangiz ham ish toʻxtamaydi.`;
  if ($("#result-meta").textContent !== said) $("#result-meta").textContent = said;
}
function headline(t) {
  const line = t.split("\n").map((l) => l.replace(LINE_HEAD, "").replace(TAG, "").replace(/\s+/g, " ").trim()).find(Boolean) || "Ovoz";
  return line.length > 80 ? `${line.slice(0, 78)}…` : line;
}
function restoreResult() {
  $("#result").classList.remove("weaving");
  $("#play").disabled = false;
  if (S.result) showResult(S.result, true);
  else $("#result").hidden = true;
  drawGo();
}
function showResult(res, keep = false) {
  const audio = $("#audio");
  S.result = res;
  S.linesOpen = false;
  const box = $("#result");
  box.hidden = false;
  box.classList.remove("weaving");
  box.classList.toggle("demo", Boolean(res.demo));
  $("#play").disabled = false;
  $("#more-list").hidden = true;
  $("#more").setAttribute("aria-expanded", "false");
  if (!keep || audio.getAttribute("src") !== res.audio) { audio.pause(); audio.src = res.audio; }
  $("#result-title").textContent = res.demo ? "Namuna: shunday chiqadi" : res.title;
  $("#save-mp3").href = `${res.audio}?yuklash=1`; $("#save-mp3").download = `${res.name}.mp3`;
  $("#save-srt").href = `${res.srt}?yuklash=1`; $("#save-srt").download = `${res.name}.srt`;
  $("#save-wav").href = `${res.wav}?yuklash=1`; $("#save-wav").download = `${res.name}.wav`;
  $("#save-wav").hidden = res.duration > 900;
  S.shareFile = null;
  const notes = (res.notes || []).filter((n) => !n.key);
  $("#notes").hidden = !notes.length;
  $("#notes").innerHTML = notes.map((n) => `<p>${esc(n.text)}</p>`).join("");
  if (!res.demo) store("oxirgi", res.id);
  drawLines(); redraw(); onTime(); drawGo();
  $$(".take").forEach((li) => li.classList.toggle("now", li.dataset.id === res.id));
}
/* Dialogda ip rangi soʻzlovchiniki, oddiy matnda har gapning oʻz rangi bor. */
function thread(res, i) {
  if (!res.dialog) return i % 4;
  const at = res.roles.findIndex((r) => r.name === res.lines[i].speaker);
  return at < 0 ? 3 : at % 4;
}
function drawLines() {
  const res = S.result;
  const limit = S.linesOpen ? res.lines.length : 10;
  $("#lines").innerHTML = res.lines.slice(0, limit).map((l, i) => {
    const tone = STATUS.emotions.emotions.find((e) => e.key === l.emotion);
    const small = [l.speaker, tone ? tone.label : ""].filter(Boolean).join(", ");
    return `<li data-i="${i}" style="--thread:var(${THREADS[thread(res, i)]})"><button type="button" class="say" data-at="${i}">${esc(l.text)}${small ? `<small>${esc(small)}</small>` : ""}${l.warn ? `<small class="warn">${esc(l.warn)}</small>` : ""}</button><button type="button" class="icon" data-redo="${i}" aria-label="Shu gapni qayta oʻqitish" title="Shu gapni qayta oʻqitish">${icon("redo")}</button></li>`;
  }).join("");
  const rest = res.lines.length - limit;
  $("#all-lines").hidden = rest <= 0;
  $("#all-lines").textContent = `Yana ${rest} ta gapni koʻrsatish`;
}

/* ---------------------------------------------------------------------- abr toʻlqini */
let base = null, raf = 0;
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const grain = (i) => { const x = Math.sin(i * 12.9898) * 43758.5453; return x - Math.floor(x); };
function buildWave(w, h, dpr) {
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
  const g = canvas.getContext("2d");
  g.scale(dpr, dpr);
  const colors = THREADS.map(css), rest = css("--line-strong");
  const step = 5, n = Math.max(1, Math.floor((w + 2) / step)), mid = h / 2;
  const res = S.job ? null : S.result;
  const peaks = res ? res.peaks : null;
  const spans = res ? res.lines : [];
  const planned = S.job ? Math.max(3, Math.min(12, (S.check && S.check.units) || 5)) : 0;
  let at = 0;
  for (let i = 0; i < n; i++) {
    let amp, color;
    if (peaks) {
      const t = ((i + 0.5) / n) * res.duration;
      while (at < spans.length - 1 && t >= (spans[at].end + spans[at + 1].start) / 2) at += 1;
      // abr matosi kabi: ikki rang chegarasida iplar aralashib ketadi
      const a = spans[at], near = a && t - a.start < a.end - t ? at - 1 : at + 1;
      const edge = a ? Math.min(Math.abs(t - a.start), Math.abs(a.end - t)) / res.duration * n : 9;
      const mix = spans[near] && edge < 4 && grain(i * 3.7) < 0.42 - edge * 0.1 ? near : at;
      color = a ? colors[thread(res, mix)] : rest;
      amp = 0;
      const from = Math.floor((i / n) * peaks.length), to = Math.max(from + 1, Math.floor(((i + 1) / n) * peaks.length));
      for (let j = from; j < to; j++) amp = Math.max(amp, (peaks[j] || 0) / 100);
      if (amp < 0.06) color = rest;
    } else {
      const x = (i / n) * planned, k = Math.floor(x);
      const swell = Math.sin((x - k) * Math.PI);
      amp = 0.12 + 0.75 * swell * (0.45 + 0.55 * grain(i + 11));
      color = colors[(grain(i * 3.7) < 0.35 - 2 * Math.min(x - k, k + 1 - x) ? k + 1 : k) % 4];
    }
    const half = Math.max(1.6, amp * (mid - 2)), soft = 0.14 + 0.24 * grain(i);
    const fade = g.createLinearGradient(0, mid - half, 0, mid + half);
    fade.addColorStop(0, tint(color, 0)); fade.addColorStop(soft / 2, tint(color, 1));
    fade.addColorStop(1 - soft / 2, tint(color, 1)); fade.addColorStop(1, tint(color, 0));
    g.fillStyle = half < 3 ? color : fade;
    g.fillRect(i * step, mid - half, 3, half * 2);
  }
  return canvas;
}
function tint(hex, alpha) {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
}
function redraw() { base = null; drawWave(); }
function drawWave() {
  const canvas = $("#wave");
  if ($("#result").hidden) return;
  const dpr = Math.min(3, window.devicePixelRatio || 1), w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h) return;
  const key = `${w}x${h}@${dpr}${S.job ? "job" : S.result && S.result.id}`;
  if (!base || base.key !== key) { base = buildWave(w, h, dpr); base.key = key; }
  if (canvas.width !== base.width || canvas.height !== base.height) { canvas.width = base.width; canvas.height = base.height; }
  const g = canvas.getContext("2d");
  const part = S.job ? progress(S.job) : played();
  const x = Math.round(part * canvas.width);
  g.clearRect(0, 0, canvas.width, canvas.height);
  g.globalAlpha = S.job ? 0.16 : part ? 0.34 : 1;
  g.drawImage(base, 0, 0);
  g.globalAlpha = 1;
  if (x > 0) g.drawImage(base, 0, 0, x, canvas.height, 0, 0, x, canvas.height);
  if (!S.job) { g.fillStyle = css("--ink"); g.fillRect(Math.min(canvas.width - 2 * dpr, Math.max(0, x - dpr)), 0, 2 * dpr, canvas.height); }
}
function played() { return S.result && S.result.duration ? Math.min(1, $("#audio").currentTime / S.result.duration) : 0; }

function onTime() {
  const res = S.result;
  if (!res || S.job) return;
  const t = $("#audio").currentTime || 0;
  $("#result-meta").textContent = `${res.voice}, ${t > 0.05 ? `${clock(t)} / ` : ""}${clock(res.duration)}${res.version > 1 ? `, ${res.version}-variant` : ""}`;
  const wave = $("#wave");
  wave.setAttribute("aria-valuemax", String(Math.round(res.duration)));
  wave.setAttribute("aria-valuenow", String(Math.round(t)));
  wave.setAttribute("aria-valuetext", `${clock(t)} / ${clock(res.duration)}`);
  let cap = res.captions[0];                      // jim turganda birinchi, pauzada oxirgi aytilgan boʻlak koʻrinadi
  for (const c of res.captions) if (c[0] - 0.05 <= t) cap = c;
  $("#caption").textContent = cap ? cap[2] : "";
  $("#caption").classList.toggle("idle", t <= 0.05 && $("#audio").paused);
  let line = -1;
  if (t > 0.05) res.lines.forEach((l, i) => { if (t >= l.start - 0.05 && t < l.end + 0.25) line = i; });
  if (line !== S.lineNow) {
    S.lineNow = line;
    $$("#lines li").forEach((li) => li.classList.toggle("now", Number(li.dataset.i) === line));
  }
}
function frame() { cancelAnimationFrame(raf); drawWave(); onTime(); if (!$("#audio").paused) raf = requestAnimationFrame(frame); }
function seek(sec, start = false) {
  const audio = $("#audio");
  const put = () => { audio.currentTime = Math.min(Math.max(0, sec), Math.max(0, S.result.duration - 0.05)); drawWave(); onTime(); };
  if (audio.readyState >= 1) put(); else { audio.addEventListener("loadedmetadata", put, { once: true }); audio.load(); }
  if (start) playNow();
}
function playNow() {
  $("#preview").pause();
  $("#audio").play().catch((e) => { if (e.name !== "AbortError") toast("Audio ochilmadi. Internetni tekshirib, qayta bosing.", "error"); });
}

function setupResult() {
  const audio = $("#audio"), wave = $("#wave"), play = $("#play");
  const face = (on) => { $("use", play).setAttribute("href", on ? "#i-pause" : "#i-play"); play.setAttribute("aria-label", on ? "Toʻxtatib turish" : "Tinglash"); };
  play.addEventListener("click", () => (audio.paused ? playNow() : audio.pause()));
  audio.addEventListener("play", () => { face(true); cancelAnimationFrame(raf); raf = requestAnimationFrame(frame); });
  audio.addEventListener("pause", () => { face(false); frame(); });
  audio.addEventListener("ended", () => { audio.currentTime = 0; frame(); });
  audio.addEventListener("seeked", frame);
  let drag = false, from = null;
  const at = (e) => { const r = wave.getBoundingClientRect(); return Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * S.result.duration; };
  wave.addEventListener("pointerdown", (e) => { if (S.job || !S.result) return; drag = true; from = e.pointerType === "mouse" ? null : [e.clientX, e.clientY]; wave.setPointerCapture(e.pointerId); if (e.pointerType === "mouse") seek(at(e)); });
  wave.addEventListener("pointermove", (e) => {
    if (!drag) return;
    if (from) { const dx = Math.abs(e.clientX - from[0]); if (dx < 10 || dx < Math.abs(e.clientY - from[1])) return; from = null; }
    seek(at(e));
  });
  wave.addEventListener("pointerup", (e) => { if (drag) seek(at(e)); drag = false; });
  wave.addEventListener("pointercancel", () => { drag = false; });
  wave.addEventListener("keydown", (e) => {
    if (S.job || !S.result) return;
    const step = { ArrowRight: 2, ArrowUp: 2, ArrowLeft: -2, ArrowDown: -2, PageUp: 10, PageDown: -10 }[e.key];
    if (step) { e.preventDefault(); seek(audio.currentTime + step); }
    else if (e.key === "Home" || e.key === "End") { e.preventDefault(); seek(e.key === "Home" ? 0 : S.result.duration); }
    else if (e.key === " " || e.key === "Enter") { e.preventDefault(); play.click(); }
  });
  $("#lines").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.at !== undefined) seek(S.result.lines[Number(b.dataset.at)].start, true);
    if (b.dataset.redo !== undefined && !S.job) run({ ...S.result.request, include_base64: undefined }, [S.result.lines[Number(b.dataset.redo)].key], S.result.id);
  });
  $("#all-lines").addEventListener("click", () => { S.linesOpen = true; drawLines(); S.lineNow = -1; onTime(); });
  $("#more").addEventListener("click", () => { const box = $("#more-list"); box.hidden = !box.hidden; $("#more").setAttribute("aria-expanded", String(!box.hidden)); });
  $("#share").addEventListener("pointerdown", () => prepareShare(S.result));
  $("#share").addEventListener("click", () => share(S.result));
  $("#copy-link").addEventListener("click", () => copyLink(S.result));
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", redraw);
}

/* ---------------------------------------------------------------------- ulashish */
function prepareShare(res) {
  if (!navigator.canShare || !res) return Promise.resolve(null);
  if (S.shareFile && S.shareFile.id === res.id) return S.shareFile.ready;
  const ready = fetch(res.audio).then((r) => { if (!r.ok) throw new Error(); return r.blob(); })
    .then((b) => new File([b], `${res.name}.mp3`, { type: "audio/mpeg" })).catch(() => { S.shareFile = null; return null; });
  S.shareFile = { id: res.id, ready };
  return ready;
}
async function share(res) {
  if (S.sharing) return;
  S.sharing = true;
  const slow = setTimeout(() => toast("Audio ulashishga tayyorlanyapti…", "info", 120000), 400);
  const file = await prepareShare(res).finally(() => { clearTimeout(slow); $("#toast").classList.remove("show"); S.sharing = false; });
  if (file && navigator.canShare({ files: [file] })) {
    try { await navigator.share({ files: [file] }); } catch (e) {
      if (e.name === "NotAllowedError") toast("Fayl tayyor. «Ulashish»ni yana bir marta bosing.");
      else if (e.name !== "AbortError") copyLink(res);
    }
    return;
  }
  copyLink(res);
}
async function copyLink(res) {
  const url = new URL(res.audio, window.location.href).href;
  try { await navigator.clipboard.writeText(url); toast("Havola nusxalandi. Uni olgan odam audioni tinglay oladi."); } catch (e) { window.prompt("Havolani nusxalang:", url); }
}

/* ====================================================================== ovozlarim */
async function loadMine() {
  try { S.mine = await api("/api/history"); } catch (e) { return; }
  S.limit = S.mine.limit;
  drawMine();
}
function drawMine() {
  const items = S.mine.items;
  $("#mine").hidden = $("#mine-link").hidden = !items.length;
  $("#mine-note").textContent = `Har bir audio ${S.mine.keep_days} kun saqlanadi va faqat shu brauzerda koʻrinadi.`;
  const groups = new Map();
  for (const it of items) groups.set(it.root, [...(groups.get(it.root) || []), it]);
  const row = (it, older) => `<li class="${older ? "older" : ""}"><div class="take ${S.result && S.result.id === it.id ? "now" : ""}" data-id="${it.id}">
      <button type="button" class="icon" data-hear="${esc(it.audio)}" data-name="${esc(it.title)}" aria-label="${esc(it.title)}: tinglash">${icon("play")}</button>
      <button type="button" class="open" data-open="${it.id}"><b>${esc(it.title)}</b><small>${esc(it.voice)}, ${clock(it.duration)}, ${day(it.created)}${it.version > 1 ? `, ${it.version}-variant` : ""}</small></button>
      <button type="button" class="icon" data-more="${it.id}" aria-expanded="${S.mineOpen === it.id}" aria-label="${esc(it.title)}: amallar">${icon("more")}</button></div>
      ${S.mineOpen === it.id ? `<div class="take-more">
        <button type="button" class="link" data-edit="${it.id}">${icon("edit")}<span>Tahrirlash</span></button>
        <a class="link" href="${esc(it.audio)}?yuklash=1" download="${esc(it.name)}.mp3">${icon("down")}<span>Yuklab olish</span></a>
        <button type="button" class="link" data-send="${it.id}">${icon("share")}<span>Ulashish</span></button>
        <button type="button" class="link" data-del="${it.id}">${icon("trash")}<span>Oʻchirish</span></button></div>` : ""}</li>`;
  $("#mine-list").innerHTML = [...groups.values()].map((g) => row(g[0], false)
    + (g.length > 1 ? (S.groupOpen === g[0].root ? g.slice(1).map((x) => row(x, true)).join("") : `<li class="older"><button type="button" class="link" data-group="${g[0].root}">Oldingi ${g.length - 1} ta varianti</button></li>`) : "")).join("");
  drawHearing();
}
let takeTurn = 0;
async function openTake(id, edit) {
  const turn = ++takeTurn;
  try {
    const res = await api(`/api/history/${id}`);
    if (turn !== takeTurn) return;
    if (S.job) { toast("Hozir boshqa audio tayyorlanyapti. Tugashini kuting yoki toʻxtating."); return; }
    showResult(res);
    if (edit) {
      const r = res.request;
      const cast = {};
      for (const role of res.roles) cast[role.name] = role.voice;
      replaceText(r.text, { voice: r.voice || S.set.voice, tone: r.style || "", speed: r.speed, pitch: r.pitch, seconds: r.seconds || 0, dialog: r.dialog !== false, cast: { ...cast, ...r.speakers }, numbers: r.read_numbers,
        lexicon: Object.entries(r.lexicon), music: r.music_id ? { id: r.music_id, name: r.music_name || "musiqa" } : null, musicVolume: r.music_volume }, "Matn va sozlamalar ochildi.");
      window.scrollTo({ top: 0, behavior: calmMotion.matches ? "auto" : "smooth" });
    } else reveal();
  } catch (e) { toast(e.message, "error"); loadMine(); }
}
function setupMine() {
  $("#mine-list").addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const d = b.dataset;
    if (d.open) openTake(d.open, false);
    if (d.edit) openTake(d.edit, true);
    if (d.more) { S.mineOpen = S.mineOpen === d.more ? "" : d.more; drawMine(); $(`[data-more="${d.more}"]`).focus(); }
    if (d.group) { S.groupOpen = d.group; drawMine(); }
    if (d.send) share(S.mine.items.find((x) => x.id === d.send));
    if (d.del) {
      if (!window.confirm("Bu audio butunlay oʻchiriladi va havolasi ishlamay qoladi. Oʻchirilsinmi?")) return;
      try {
        await api(`/api/history/${d.del}`, { method: "DELETE" });
        if (hearing && S.mine.items.some((x) => x.id === d.del && x.audio === hearing)) $("#preview").pause();
        if (S.result && S.result.id === d.del) { $("#audio").pause(); S.result = null; store("oxirgi", ""); restoreResult(); }
        toast("Audio oʻchirildi.");
      } catch (err) { toast(err.message, "error"); }
      loadMine();
    }
  });
}

/* ====================================================================== ishga tushirish */
async function connect() {
  $("#offline").hidden = true;
  try {
    await loadStatus();
    const got = await api(`/api/voices?engine=${engine()}`);
    S.voices = got.voices.map((v) => ({ tags: [], note: "", tone: "", ...v }));
    if (!voiceOf(S.set.voice)) S.set.voice = got.default || (S.voices[0] || {}).id || "";
    if (!STATUS.features.studio) throw new Error("Ovozlashtirish hali sozlanmagan: sayt egasi kalit qoʻshishi kerak.");
  } catch (e) {
    $("#offline p").textContent = e.message;
    $("#offline").hidden = false;
    return;
  }
  S.ready = true;
  drawStarts(); drawTools(); drawVoices(); drawWho(); drawSettings(); drawLexicon();
  onText();
  await loadMine();
  const running = (S.mine && S.mine.active[0]) || (store("ish") ? { id: store("ish"), state: "queued" } : null);
  const last = store("oxirgi");
  if (last && S.mine && S.mine.items.some((x) => x.id === last)) {
    try { const res = await api(`/api/history/${last}`); if (!S.job) showResult(res); } catch (e) { /* muddati tugagan */ }
  }
  if (running && !S.job) follow(running);
  if (!S.result && !S.job) showDemo();
  if (S.limit && !S.job) fault(`Bugungi limit tugagan. Yangi limit soat ${hour(S.limit.until)} da ochiladi.`, true);
}
async function showDemo() {
  try {
    const demo = await api("/static/namuna/namuna.json");
    if (!S.result && !S.job) showResult({ ...demo, id: "namuna", demo: true, audio: "/static/namuna/namuna.mp3", srt: "", wav: "", roles: demo.roles || [], notes: [] });
  } catch (e) { /* namuna boʻlmasa ham sahifa ishlaydi */ }
}

load();
setupTools(); setupText(); setupCheck(); setupVoices(); setupPanel(); setupSettings(); setupGo(); setupResult(); setupMine(); setupHearing();
$("#offline button").addEventListener("click", connect);
const ownDraft = () => { try { return sessionStorage.getItem("ovoz.draft"); } catch (e) { return null; } };
$("#text").value = $("#text").value || (ownDraft() ?? store("draft") ?? "");
$("#starts").hidden = Boolean(text());
connect();
