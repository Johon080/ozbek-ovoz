/* Ovoz studiyasi: ovoz tizimi (Gapiring yoki Google), matn varagʻi, ohanglar, ovoz tanlash, fondagi ish, natija va tarix.
   Qatorlar koʻrinishi, loyihalar va model fayllari: ustaxona.js. */
"use strict";

const STARTS = [
  { key: "reklama", name: "Reklama", about: "Chegirma eʼloni, diktor ovozida", voice: "Orus", text: `[reklama] Diqqat! «Bahor» doʻkonlarida faqat shu hafta barcha kiyimlarga 30 foiz chegirma!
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
  { key: "hikoya", name: "Hikoya", about: "Ertak va audiokitob", voice: "@ertakchi", text: `[hikoya] Qadim zamonda, togʻlar orasidagi kichik qishloqda bir chol yashagan ekan. [pauza 1s]
[sokin] Har tong u bogʻiga chiqib, daraxtlari bilan gaplashar ekan.
[qorqib] Bir kuni yarim tunda eshik taqillabdi...
[pichirlab] «Kim u?» deb soʻrabdi chol.` },
  { key: "multfilm", name: "Multfilm", about: "Bola va bobo gaplashadi", voice: "", text: `Bola: Bobojon, qarang, qorbobo yasadim!
Bobo: Voy, barakalla! [yengil kulgi] Burni sabzidanmi?
Bola: Yoʻq... burnini quyon yeb qoʻydi.
Bobo: Mayli, bolam, oshxonada yana sabzi bor.` },
  { key: "tabrik", name: "Tabrik", about: "Tugʻilgan kun, bayram", voice: "Sulafat", text: `[mehribon] Aziz ustozim! Bugungi qutlugʻ kuningiz muborak boʻlsin.
[xursand] Sizga mustahkam sogʻlik, uzoq umr va oilaviy baxt tilayman!
[kulib] Shogirdlaringiz sizni juda yaxshi koʻradi.` },
  { key: "yangilik", name: "Yangilik", about: "Rasmiy diktor oʻqishi", voice: "Charon", text: `[jiddiy] Assalomu alaykum. Kunning asosiy xabarlari.
[jiddiy] Toshkentda yangi metro bekati ochildi. U kuniga 45 000 yoʻlovchiga xizmat koʻrsatadi.
[jiddiy] Ertaga havo ochiq, harorat 12–14 °C boʻladi.` },
  { key: "avtojavob", name: "Avtojavob", about: "Kompaniya telefoni uchun", voice: "Achernar", text: `[mehribon] Assalomu alaykum! «Bahor» kompaniyasiga qoʻngʻiroq qilganingiz uchun rahmat.
Buyurtma berish uchun 1 ni, yetkazib berish boʻyicha savollar uchun 2 ni bosing.
Operator bilan gaplashish uchun kutib turing.` },
];
/* Gapiring uchun oʻz namunalari. Butun matn bitta uslubda: bir xil uslubdagi gaplar bir nafasda, ravon oʻqiladi */
const LOCAL_STARTS = [
  { key: "reklama", name: "Reklama", about: "Chegirma haqida, jonli ohang", voice: "f1", text: `[yordamchi quvnoq] «Bahor» doʻkonlarida katta chegirma boshlandi! Faqat shu hafta barcha kiyimlar 30 foiz arzon.
[yordamchi quvnoq] Birinchi yuzta xaridorga esa sovgʻamiz bor. Shoshiling, aksiya yakshanbagacha!
[yordamchi quvnoq] Manzil: Toshkent, Chilonzor tumani. Telefon raqami: +998 90 123 45 67.` },
  { key: "video", name: "YouTube", about: "Jonli, tabiiy suhbat ohangi", voice: "f1", text: `[doʻstona] Salom, doʻstlar! Bugun telefon batareyasini ikki baravar uzoq ishlatishning 5 ta oson usulini koʻrsataman.
[doʻstona] Birinchisi juda oddiy: ekran yorugʻligini 50% ga tushiring. Beshinchisini esa koʻpchilik bilmaydi!
[doʻstona] Oxirigacha koʻring, foydasi tegadi.` },
  { key: "dialog", name: "Dialog", about: "F1 va M1 suhbatlashadi", voice: "f1", cast: { Malika: "f1", Ali: "m1" }, text: `Ali: [doʻstona] Salom, Malika! Qalaysan?
Malika: [kulgi] Ali? Seni koʻrmaganimga ancha boʻldi-ku!
Ali: [doʻstona] Ha, ishlar koʻp edi. Lekin endi boʻshman.
Malika: [yordamchi samimiy] Unda bugun choyga kel, maza qilib gaplashamiz.` },
  { key: "ertak", name: "Ertak", about: "Bolalarga, shoshilmasdan", voice: "f1", text: `[ertak] Bir bor ekan, bir yoʻq ekan. Qalin oʻrmonda kichkina quyoncha yashagan ekan.
[ertak] Bir kuni u uzoq togʻ ortiga sayohatga chiqibdi. Yarim yoʻlda esa osmonni qora bulut qoplabdi.
[ertak] Shunda quyoncha katta eman tagiga yashirinibdi.` },
  { key: "yangilik", name: "Yangiliklar", about: "Diktor oʻqishi", voice: "m1", text: `[yangiliklar] Assalomu alaykum. Kunning asosiy xabarlari.
[yangiliklar] Toshkentda yangi metro bekati ochildi. U kuniga 45 000 yoʻlovchiga xizmat koʻrsatadi.
[yangiliklar] Togʻli hududlarda qor koʻchishi xavfi eʼlon qilindi. Ertaga havo ochiq, harorat 12–14 °C boʻladi.` },
  { key: "vazira", name: "Eslatma", about: "Rasmiy, xotirjam ohang", voice: "f1", text: `[rasmiy xotirjam] Assalomu alaykum! Eslatib oʻtamiz: 26-dekabr kuni soat 14:30 da uchrashuvingiz bor.
[rasmiy xotirjam] Mahsulot boʻyicha qoldiq 527 000 soʻm. Eʼtiboringiz uchun rahmat.` },
  { key: "avtojavob", name: "Avtojavob", about: "Kompaniya telefoni uchun", voice: "f1", text: `[yordamchi samimiy] Assalomu alaykum! «Bahor» kompaniyasiga qoʻngʻiroq qilganingiz uchun rahmat.
[yordamchi samimiy] Buyurtma berish uchun 1 ni, yetkazib berish boʻyicha savollar uchun 2 ni bosing.
[yordamchi samimiy] Operator bilan gaplashish uchun kutib turing.` },
  { key: "kitob", name: "Audio kitob", about: "Uzoq tinglashga qulay", voice: "m1", text: `[audio kitob] Kech kuz edi. Bogʻdagi daraxtlar yalangʻochlanib, yoʻlaklarni sariq barglar qoplagan edi.
[audio kitob] Chol eski kursida oʻtirib, uzoqqa tikilardi. U oʻgʻlini kutardi.` },
];
const starts = () => (local() ? LOCAL_STARTS : STARTS);
const CHIPS = [
  ["Hammasi", () => true], ["Sevimli", (v) => S.stars.has(v.id)], 
  ["Ayol", (v) => v.gender === "ayol"], ["Erkak", (v) => v.gender === "erkak"], ["Yoshlar", (v) => v.group === "Yoshlar"],
  ["Bolalar", (v) => v.group === "Bolalar va oʻsmirlar"], ["Keksalar", (v) => v.group === "Otaxon va onaxonlar"], ["Dublaj", (v) => v.group === "Dublaj va personajlar"],
];
/* Yosh toifalari toʻliq turadi: bunday ovoz boʻlmasa, sahifa buni yashirmaydi va nima qilish mumkinligini aytadi */
const AGES = [["ogil", "Oʻgʻil bola"], ["qiz", "Qiz bola"], ["osmir", "Oʻsmir"], ["yosh", "Yosh"], ["orta", "Oʻrta yosh"], ["katta", "Katta yosh"], ["bobo", "Bobo"], ["buvi", "Buvi"]];
const TIMBRES = [["ingichka", "Ingichka"], ["oʻrta", "Oʻrtacha"], ["yoʻgʻon", "Yoʻgʻon"]];
const USES = [["reklama", "Reklama"], ["yangilik", "Diktor, yangilik"], ["hikoya", "Hikoya, ertak"], ["video", "Video"], ["podkast", "Podkast"], ["taqdimot", "Taqdimot"], ["dialog", "Dialog"], ["tabrik", "Tabrik"], ["multfilm", "Multfilm"]];
const PAUSES = [["0,5 soniya", "[pauza 0.5s]"], ["1 soniya", "[pauza 1s]"], ["2 soniya", "[pauza 2s]"], ["3 soniya", "[pauza 3s]"]];
/* talaffuz: "diktor" - yozilganidek, adabiy; "toshkent" - jonli suhbatdagidek; "" - talaffuz tanlovi boʻlmagan paytdagi audio va loyihalar */
const DEFAULTS = { engine: "", per: {}, picked: {}, talaffuz: "diktor", voice: "", tone: "", speed: 1, pace: "", pitch: 0, timbre: 0, seconds: 0, numbers: true, dialog: true, cast: {}, lexicon: [],
  music: null, musicVolume: 0.25, ambience: "", ambienceVolume: 0.3, effectsVolume: 0.6, model: "", swap: null, volume: 0 };
const SPEECH = {
  diktor: "Professional diktordek: adabiy, aniq va ravon.",
  toshkent: "Jonli suhbatdek: «men ham» emas, «manam» deydi. Doʻstona reklama va dialogga mos.",
  "": "Bu audio talaffuz tanlanmasdan tayyorlangan. Birini tanlasangiz, matn qayta oʻqilishi mumkin.",
};
const THREADS = ["--cobalt", "--ishkor", "--anor", "--zafar"];
const PAGE = 40;                                                 // kutubxonada bir marta shuncha audio chiziladi: minglab boʻlsa ham sahifa sekinlashmaydi
const TAG = /\[([^\[\]\n]{1,40})\]/g;
const VOICE_TAG = /^ovoz\s*[:=]?\s*(.+)$/i;
const LINE_HEAD = /^\s*(?:(?:\[[^\[\]\n]{1,40}\]\s*)*)(\p{L}[\p{L}\p{N}_ ʻʼ'’‘`-]{0,39}?)\s*:\s+/u;
const NAME = /^(\p{L}[\p{L}\p{N}_ ʻʼ'’‘`-]{0,39}?)\s*:\s+/u;

const S = {
  set: { ...DEFAULTS }, voices: [], stars: new Set(), chip: 0, find: "", age: "", timbre: "", use: "", role: "", wholeText: false, tray: "", group: "", section: "",
  catalogs: {}, tones: [], speech: {}, names: {}, presets: [], sounds: [], view: "matn",
  check: null, job: null, result: null, demo: null, mine: null, uploading: null, limit: null, ready: false, linesOpen: false, findMine: "", mineShown: PAGE,
};
const engine = () => S.set.engine;
const system = () => STATUS.engines.find((e) => e.name === S.set.engine) || STATUS.engines[0];
/* Sahifadagi boʻlim: Google tizimi ikkiga boʻlinadi, "google" va "diktor". Server uchun ikkalasi ham bitta tizim */
const DIKTOR = "diktor";
const sectionOf = (v) => (v && v.section) || "";
const listed = () => S.voices.filter((v) => (!v.hidden || v.id === S.set.voice) && sectionOf(v) === S.section);
const place = () => (S.section === DIKTOR ? DIKTOR : engine());
const local = () => Boolean(STATUS && S.set.engine && system().local);
const maxChars = () => (STATUS && S.set.engine ? system().max_chars : 20000);
const text = () => $("#text").value;
/* Diktor hozir topilmayotgan boʻlsa ham tanlangani va ismi saqlanadi: tayyor audiosi ishlayveradi, yangi gap oʻqitilsa, bu oldindan aytiladi */
const missing = () => (S.catalogs[engine()] || {}).missing || {};
const voiceOf = (id) => S.voices.find((v) => v.id === id) || (missing()[id] ? { id, name: missing()[id], note: "hozir ishlamayapti", gone: true, gender: "", tone: "", group: "", tags: [] } : undefined);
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

const plain = (s) => s.toLowerCase().replace(/[ʻʼ'’‘`\s]/g, "");
function isTone(name) {
  const k = plain(name);
  if (local() && (k === "tez" || k === "sekin")) return false;                         // Gapiringda bular surʼat, ohang emas
  return k === "oddiy" || Object.hasOwn(S.names, k);
}
/* Ism faqat soʻzlovchi boʻlsa ajratiladi: «Manzil: Toshkent» qatorida bu soʻz oʻqiladigan matnning oʻzi */
const isRole = (name) => S.set.dialog && (!S.check || ((S.check.dialog && S.check.roles) || []).some((r) => plain(r.name) === plain(name)));
/* Qator boshi: ism, [ovoz: ...], ohang, surʼat, [tezlik ...], [balandlik ...]. Belgilar ismdan oldin ham, keyin ham turadi. Qolgani matn. */
const SETS = { ovoz: "voice", tezlik: "rate", balandlik: "gain" };
function readLine(line) {
  const got = { lead: line.match(/^\s*/)[0], head: "", voice: "", tone: "", pace: "", rate: "", gain: "" };
  let rest = line.slice(got.lead.length);
  const tags = () => {
    for (let m; (m = rest.match(/^\[([^\[\]\n]{1,40})\]\s*/)); rest = rest.slice(m[0].length)) {
      const inner = m[1].trim(), set = inner.match(/^(ovoz|tezlik|balandlik)\s*[:=]?\s*(.+)$/i), k = plain(inner);
      const part = set ? SETS[set[1].toLowerCase()] : local() && (k === "tez" || k === "sekin") ? "pace" : isTone(inner) ? "tone" : "";
      if (!part || got[part]) return;
      got[part] = set ? set[2].trim() : inner;
    }
  };
  tags();
  const other = rest.match(/^(?:\[[^\[\]\n]{1,40}\]\s*)*/)[0], name = NAME.exec(rest.slice(other.length));
  if (name && isRole(name[1])) { got.head = name[0]; rest = other + rest.slice(other.length + name[0].length); tags(); }
  got.body = rest;
  return got;
}
const writeLine = (x) => x.lead + x.head + (x.voice ? `[ovoz: ${x.voice}] ` : "") + (x.tone ? `[${x.tone}] ` : "") + (x.pace ? `[${x.pace}] ` : "") + (x.rate ? `[tezlik ${x.rate}] ` : "") + (x.gain ? `[balandlik ${x.gain}] ` : "") + x.body;
/* Qatorning ohangi: boshidagi ohang tegi almashtiriladi, boʻlmasa ism va ikki nuqtadan keyin qoʻyiladi. */
const toneLine = (line, tone) => writeLine({ ...readLine(line), tone });
const cap = (t) => t.charAt(0).toUpperCase() + t.slice(1);

/* write: matnga yoziladigan nomi; key: serverga «butun matn uslubi» sifatida ketadigan kaliti */
function addTone(write) {
  const key = write;
  if (S.wholeText) {
    const all = (S.tones.find((t) => t.write === write) || { key: "" }).key;
    S.set.tone = S.set.tone === all ? "" : all;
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
    const headEnd = to - readLine(t.slice(from, to)).body.length;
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
  if (!n) leaveProject();
  $("#starts").hidden = n > 0;
  $("#save-project").hidden = !n;
  if (n && hearing.includes("/misol-")) $("#preview").pause();       // tugmasi yashirindi, ovozi ham toʻxtasin
  $("#clear").hidden = !n;
  const count = $("#count");
  const max = maxChars();
  count.classList.toggle("over", S.ready && n > max);
  if (S.ready && n > max) count.textContent = `${fmtNum(n)} belgi. Koʻpi bilan ${fmtNum(max)} belgi boʻlsin.`;
  else if (!n) count.textContent = `Lotin yoki kirill, ${fmtNum(max)} belgigacha`;
  else count.textContent = `${fmtNum(n)} belgi, ${S.set.seconds ? `${S.set.seconds} soniyaga sigʻdiriladi` : `taxminan ${duration((S.check && S.check.for === t ? S.check.seconds : n / 14.5 / S.set.speed))}`}`;
  cancelAnimationFrame(drawFrame);
  drawFrame = requestAnimationFrame(() => { grow(); drawMarks(); drawRows(); });
  clearTimeout(checkTimer);
  if (!n) { S.check = null; if (checkRun) checkRun.abort(); drawCheck(); drawWho(); }
  else if (S.ready) checkTimer = setTimeout(check, 450);
  if (S.textFault === "empty" ? t.trim() : S.textFault === "long" && n <= max) fault("");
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
function toneName(key) {
  const t = S.tones.find((x) => x.key === key);
  return t ? (t.group ? cap(t.write) : t.label) : "";
}
function drawTools() {
  if (!STATUS) return;
  const tone = toneName(S.set.tone);
  $("#tone-label").textContent = tone || "Ohang";
  $$(".tool[data-tray]").forEach((b) => {
    b.setAttribute("aria-expanded", String(S.tray === b.dataset.tray));
    b.classList.toggle("on", b.dataset.tray === "tones" && Boolean(tone));
  });
  $("#tray").hidden = !S.tray;
  if (!S.tray && hearing && $$("#tray [data-hear]").some((b) => b.dataset.hear === hearing)) $("#preview").pause();
}
/* Uslub tanlanmasa qaysi biri ishlaydi: talaffuz va ovozga qarab (server ham shuni qoʻyadi) */
function usualTone() {
  const ways = S.speech[S.set.talaffuz] || {}, v = voiceOf(S.role ? roleVoice(S.role) : S.set.voice) || {}, key = v.habit || ways[v.base || v.id] || ways[""];
  return S.tones.find((t) => (key ? t.key === key : t.usual));
}
/* Uslub namunasi hozir tanlangan ovozda (F1 yoki M1) eshitiladi */
function toneSample(t) {
  if (!t.previews) return t.preview;
  const v = voiceOf(S.role ? roleVoice(S.role) : S.set.voice) || {};
  return t.previews[v.base || v.id] || t.previews.f1;
}
const PRESETS = "Tayyor uslublar";
function drawTray() {
  const cell = (label, value, preview, on, kind, note = "") => `<div class="cell ${on ? "on" : ""}">${preview ? `<button type="button" class="hear" data-hear="${esc(preview)}" aria-label="${esc(label)}: namunani tinglash">${icon("play")}</button>` : ""}<button type="button" class="pick" data-${kind}="${esc(value)}" ${kind === "tone" && S.wholeText ? `aria-pressed="${on}"` : ""}>${esc(label)}${note ? `<small>${esc(note)}</small>` : ""}</button></div>`;
  const box = $("#tray");
  if (S.tray === "tones") {
    const names = [...new Set(S.tones.map((t) => t.group || "Ohanglar"))], groups = S.presets.length ? [PRESETS, ...names] : names;
    if (!groups.includes(S.group)) S.group = local() ? groups[0] : names[0];
    const usual = usualTone();
    const on = (t) => S.wholeText && S.set.tone === t.key, flat = [voiceOf(S.role ? roleVoice(S.role) : S.set.voice)].find((v) => v && v.plain);
    const cells = S.group === PRESETS
      ? S.presets.map((p) => (p.available ? cell(p.label, p.key, "", S.wholeText && presetOn(p), "preset", p.note)
        : `<div class="cell off"><button type="button" class="pick" data-lack="${esc(p.key)}">${esc(p.label)}<small>bu tizimda yoʻq</small></button></div>`))
      : [...(S.group === names[0] ? [usual ? cell("Odatdagi", S.wholeText || !S.set.tone ? "" : usual.write, toneSample(usual), S.wholeText && !S.set.tone, "tone", `${usual.label.toLowerCase()} ohang`)
        : cell("Oddiy", "", "", S.wholeText && !S.set.tone, "tone")] : []),
        ...S.tones.filter((t) => (t.group || "Ohanglar") === S.group).map((t) => cell(t.label, t.write, toneSample(t), on(t), "tone", t.note))];
    box.innerHTML = `<div class="tray-top"><div class="choice"><label><input type="radio" name="where" value="here" ${S.wholeText ? "" : "checked"}><span>Shu gapga</span></label><label><input type="radio" name="where" value="all" ${S.wholeText ? "checked" : ""}><span>Butun matnga</span></label></div>
      <p>${S.wholeText ? "Ohang belgilanmagan hamma gap shu ohangda oʻqiladi." : "Kursor turgan qator yoki belgilangan soʻzlar shu ohangda oʻqiladi."}</p></div>
      ${flat ? `<p class="tray-note"><b translate="no">${esc(flat.name)}</b> bitta uslubda oʻqiydi. Uslub kerak boʻlsa, F1 yoki M1 ni tanlang.</p>` : ""}
      ${groups.length > 1 ? `<div class="groups" role="group" aria-label="Uslub guruhlari">${groups.map((g) => `<button type="button" data-group="${esc(g)}" aria-pressed="${g === S.group}">${esc(g)}</button>`).join("")}</div>` : ""}
      <div class="cells ${local() || S.group === PRESETS ? "noted" : ""}">${cells.join("")}</div>`;
  } else if (S.tray === "sounds") {
    const none = local() ? "<p class=\"tray-note\">Yoʻtal, esnash, yigʻi va boshqa tovushlar Gapiring modelida yoʻq: ular Google ovozlarida bor.</p>" : "";
    box.innerHTML = `<div class="tray-top"><p>Tovush kursor turgan joyda eshitiladi.</p></div>
      <p class="tray-name">Ovozning oʻzidan</p><div class="cells">${S.sounds.map((e) => cell(e.label, `[${e.write}]`, e.preview, false, "sound")).join("")}</div>${none}
      <p class="tray-name">Ovoz effektlari, alohida trekda</p><div class="cells">${STATUS.emotions.effects.map((e) => cell(e.label, `[${e.write}]`, e.preview, false, "sound")).join("")}</div>`;
  } else if (S.tray === "pauses") {
    box.innerHTML = `<div class="tray-top"><p>Kursor turgan joyda jim turadi. Nuqta va boʻsh qatorda oʻzi ham qisqa toʻxtaydi.</p></div><div class="cells">${PAUSES.map(([l, t]) => cell(l, t, "", false, "sound")).join("")}</div>`;
  }
  drawHearing();
}
const presetOn = (p) => (S.tones.find((t) => t.key === p.style || t.write === p.style) || { key: "" }).key === S.set.tone && (p.ambience || "") === S.set.ambience && S.preset === p.key;
/* Tayyor uslub: bitta gapga faqat ohangi, butun matnga esa ovozi, foni va tezligi bilan qoʻyiladi. */
function usePreset(key) {
  const p = S.presets.find((x) => x.key === key), tone = S.tones.find((t) => t.key === p.style || t.write === p.style);
  if (!S.wholeText) { addTone(tone ? tone.write : ""); if (p.voice || p.ambience) toast("Bu gapga faqat ohangi qoʻyildi. Ovozi va foni «Butun matnga» tanlanganda qoʻshiladi."); return; }
  const before = JSON.stringify(S.set), was = S.preset;
  // ovozni oldingi uslub almashtirgan boʻlsa, odam tanlagan ovozdan boshlanadi
  const mine = S.set.swap && S.set.swap.now === S.set.voice && voiceOf(S.set.swap.was) ? S.set.swap.was : S.set.voice;
  const now = voiceOf(mine) || {}, base = now.base || now.id;
  const voice = p.voice ? [p.voice, `${base}-${p.voice}`].find(voiceOf) || "" : "";
  S.preset = p.key;
  S.set = { ...S.set, tone: tone ? tone.key : "", ambience: p.ambience || "", speed: p.speed || 1, voice: voice || mine, swap: voice ? { was: mine, now: voice } : null };
  changed(); drawTools(); drawTray(); drawVoices(); drawWho();
  const lack = p.voice && !voice;
  toast(`«${p.label}» uslubi qoʻyildi.${lack ? ` ${now.name} ovozida ton effekti yoʻq: F1 yoki M1 ni tanlang.` : p.why ? ` ${p.why}` : ""}`, "info", 5000, { label: "Qaytarish", run: () => { S.set = JSON.parse(before); S.preset = was; changed(); drawTools(); drawTray(); drawVoices(); drawWho(); } });
}
function tellLack(key) {
  const p = S.presets.find((x) => x.key === key), other = STATUS.engines.find((e) => !e.local && e.available);
  toast(p.why, "info", 7000, other ? { label: "Googleʼga oʻtish", run: () => switchSystem(other.name) } : null);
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
  $("#tray").addEventListener("change", (e) => { if (e.target.name === "where") { S.wholeText = e.target.value === "all"; drawTray(); $(`#tray input[value="${e.target.value}"]`).focus({ preventScroll: true }); } });
  $("#tray").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b || b.dataset.hear) return;
    if (b.dataset.group) { S.group = b.dataset.group; const x = $("#tray .groups").scrollLeft; drawTray(); $("#tray .groups").scrollLeft = x; $$("#tray [data-group]").find((g) => g.dataset.group === S.group).focus({ preventScroll: true }); return; }
    if (b.dataset.lack) { tellLack(b.dataset.lack); return; }
    if (b.dataset.preset) usePreset(b.dataset.preset);
    if (b.dataset.tone !== undefined) { S.preset = ""; addTone(b.dataset.tone); }
    if (b.dataset.sound !== undefined) addSound(b.dataset.sound);
    if (!wide.matches && !S.wholeText) closeTray();
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && S.tray && !$("#sheet").open) { closeTray(); $("#text").focus(); } });
}

/* ====================================================================== qisqa namunalar (bitta pleyer) */
let hearing = "", free = false;                          // free: tugmasi [data-hear] emas (qator oʻzi boshqaradi)
function hear(url, own = false) {
  const a = $("#preview");
  if (hearing === url) { a.pause(); return; }
  $("#audio").pause();
  hearing = url; free = own;
  a.src = url;
  a.play().catch((e) => { if (e.name !== "AbortError") { hearing = ""; drawHearing(); toast("Audio ochilmadi. Internetni tekshiring.", "error"); } });
  drawHearing();
}
function drawHearing() {
  if (hearing && !free && !$$("[data-hear]").some((b) => b.dataset.hear === hearing)) $("#preview").pause();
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
  const s = S.set, own = local();
  return {
    // Google ovozida tembr ton bilan birga suriladi (null), surgich shu joydan boshlab oʻzgartiradi; Gapiringda ikkalasi alohida
    model: own ? s.model : "", pace: own ? s.pace || null : null, timbre: own ? s.timbre : s.timbre ? Math.max(-6, Math.min(6, s.pitch + s.timbre)) : null,
    ambience: s.ambience || null, ambience_volume: s.ambienceVolume, effects_volume: s.effectsVolume, voice_volume: s.volume,
    talaffuz: s.talaffuz || null, text: text(), engine: engine(), voice: S.set.voice || null, style: S.set.tone || null, speed: S.set.seconds ? 1 : S.set.speed, pitch: S.set.pitch,
    seconds: S.set.seconds || null, dialog: S.set.dialog ? null : false, speakers: cast, read_numbers: S.set.numbers, lexicon,
    music_id: S.set.music ? S.set.music.id : null, music_name: S.set.music ? S.set.music.name : "", music_volume: S.set.musicVolume,
  };
}
/* Tayyor audio hozirgi matn va sozlamalarga mosmi? Eski audiolarda yangi sozlamalar yozilmagan: ular odatiy hisoblanadi. */
const OLD_REQUEST = { talaffuz: null, model: "", pace: null, timbre: null, ambience: null, ambience_volume: 0.3, effects_volume: 0.6, voice_volume: 0 };
function sameAs(res) {
  if (!res || !res.request) return false;
  const now = request(), was = { ...OLD_REQUEST, ...res.request };
  const flat = (v) => (v && typeof v === "object" ? JSON.stringify(Object.entries(v).sort()) : JSON.stringify(v));
  const idle = { music_name: true, music_volume: !now.music_id, ambience_volume: !now.ambience, effects_volume: !/\[\s*effekt/i.test(now.text) };
  return Object.keys(now).every((k) => idle[k] || flat(now[k]) === flat(was[k]));
}

/* Tayyor gaplar shu audiodan olinadi: toʻxtagan ish yoki sinab eshitilgan qator eng yangisi */
const baseId = () => S.partial || (S.result && !S.result.demo ? S.result.id : null);
async function check() {
  const t = text();
  if (!t.trim() || t.length > maxChars()) { S.check = null; drawCheck(); return; }
  if (checkRun) checkRun.abort();
  checkRun = new AbortController();
  try {
    const got = await api("/api/check", { json: { ...request(), base: baseId() }, signal: checkRun.signal });
    if (text() !== t) return;
    const names = (got.roles || []).map((r) => r.name).join();
    const before = ((S.check && S.check.roles) || []).map((r) => r.name).join();
    S.check = { ...got, for: t };
    S.limit = got.limit;
    if (S.textFault === "voice" && !got.problem && !got.limit) fault("");      // boshqa ovoz tanlandi: eski ogohlantirish turib qolmasin
    if (names !== before && Object.keys(S.set.cast).length) { check(); return; }      // saqlangan rollar endi hisobga olinadi
    if (S.role && !got.roles.some((r) => r.name === S.role)) { S.role = ""; drawVoices(); }
    drawCheck(); drawMarks(); onCount(); drawGo(); drawWho(); drawRows();
  } catch (e) { /* tekshiruv yordamchi: internet uzilsa, yozishga xalaqit bermaydi */ }
}
function onCount() {
  const t = text();
  if (t && t.length <= maxChars() && !S.set.seconds && S.check.seconds) $("#count").textContent = `${fmtNum(t.length)} belgi, taxminan ${duration(S.check.seconds)}`;
}

function drawCheck() {
  const c = S.check;
  const cast = $("#cast");
  cast.hidden = !(c && c.dialog && c.roles.length);
  const at = document.activeElement && document.activeElement.dataset.role;
  if (!cast.hidden) {
    cast.innerHTML = c.roles.map((r, i) => {
      const v = voiceOf(r.voice);
      return `<button type="button" class="role" data-role="${esc(r.name)}" style="--thread:var(${THREADS[i % 4]})" aria-label="${esc(r.name)}: ovozi ${esc(v ? v.name : r.voice)}, almashtirish"><b translate="no">${esc(r.name)}</b><span>${esc(v ? v.name : r.voice)}</span></button>`;
    }).join("");
    if (at) focusRole(at);
  }
  const box = $("#advice"), parts = [], tags = [...text().matchAll(TAG)].map((m) => m[1].trim());
  const typed = (name) => tags.find((x) => plain(x) === plain(name)) || name;      // belgi foydalanuvchi yozgandek koʻrinadi
  if (c) {
    // aybdor belgi matnda yozilgan boʻlsa, oʻsha oʻchiriladi; rol yoki umumiy ovoz boʻlsa, roʻyxatdan boshqasi tanlanadi
    const nameOf = (id) => (voiceOf(id) || { name: id }).name;
    const other = (id) => {
      const tag = tags.find((x) => { const m = VOICE_TAG.exec(x); return m && [id, nameOf(id)].some((n) => plain(n) === plain(m[1])); }), r = c.dialog && c.roles.find((x) => x.voice === id);
      return `<button type="button" class="btn secondary small" ${tag ? `data-lose="${esc(tag)}">Belgini oʻchirish` : `data-other="${r ? esc(r.name) : ""}">Ovoz tanlash`}</button>`;
    };
    (c.lost || []).slice(0, 3).forEach((id) => parts.push(`<div class="tip"><p>«${esc(nameOf(id))}» ovozi hozir ishlamayapti. Boshqa ovozni tanlang.</p>${other(id)}</div>`));
    if (c.limit && c.limit.voice) parts.push(`<div class="tip"><p>${esc(nameOf(c.limit.voice))}: bugungi limiti tugadi, yangisi soat ${hour(c.limit.until)} da ochiladi. Hozircha boshqa ovozni tanlang.</p>${other(c.limit.voice)}</div>`);
    (c.cannot || []).slice(0, 4).forEach((name) => parts.push(`<div class="tip"><p><b translate="no">[${esc(typed(name))}]</b> Gapiring modelida yoʻq: shu joy oddiy oʻqiladi, soxta effekt qoʻyilmaydi.</p><button type="button" class="btn secondary small" data-lose="${esc(name)}">Oʻchirish</button></div>`));
    (c.flat || []).forEach((name) => parts.push(`<div class="tip"><p><b translate="no">${esc(name)}</b> bitta uslubda oʻqiydi: tanlangan uslub va tovushlar bu ovozda ishlamaydi.</p></div>`));
    (c.weak || []).slice(0, 2).forEach((name) => parts.push(`<div class="tip"><p><b translate="no">[${esc(typed(name))}]</b> Gapiringda koʻpincha eshitilmaydi.</p><button type="button" class="btn secondary small" data-lose="${esc(name)}">Oʻchirish</button></div>`));
    c.unknown.slice(0, 5).forEach((u, i) => parts.push(`<div class="tip"><p>${u.suggest ? `<b translate="no">${esc(u.tag)}</b> tushunarsiz. <b translate="no">[${esc(u.suggest)}]</b> boʻlsa kerak.` : `<b translate="no">${esc(u.tag)}</b> tushunarsiz, oʻqilmaydi.`}</p>${u.suggest ? `<button type="button" class="btn secondary small" data-fix="${i}">Tuzatish</button>` : `<button type="button" class="btn secondary small" data-drop="${i}">Oʻchirish</button>`}</div>`));
    if (c.changes.length) {
      parts.push(`<details class="reads" ${S.readsOpen ? "open" : ""}><summary>Qanday oʻqiladi: ${c.changes.length} ta ${S.set.talaffuz === "toshkent" ? "soʻz va son" : "son va qisqartma"}</summary><ul>${c.changes.map((x) => `<li><b translate="no">${esc(x.from)}</b><span translate="no">${esc(x.to)}</span><button type="button" class="icon" data-say="${esc(x.from)}" data-as="${esc(x.to)}" aria-label="${esc(x.from)}: boshqacha oʻqitish">${icon("edit")}</button></li>`).join("")}</ul></details>`);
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
    if (b.dataset.other !== undefined) openPanel("voices", b.dataset.other);
    else if (b.dataset.lose) {
      const m = [...text().matchAll(TAG)].find((x) => plain(x[1]) === plain(b.dataset.lose)) || [...text().matchAll(/<[^<>\n]{1,40}>/g)].find((x) => plain(x[0]).includes(plain(b.dataset.lose).replace(/[<>]/g, "")));
      if (m) put("", m.index, m.index + m[0].length + (text()[m.index + m[0].length] === " " ? 1 : 0));
    } else if (b.dataset.fix !== undefined || b.dataset.drop !== undefined) {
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
const wordsOf = (find) => find.split(/\s+/).map(plain).filter(Boolean);
/* Ruscha sahifada ekranda koʻringan ruscha soʻz boʻyicha ham topiladi */
const fits = (words, ...about) => { const all = plain([...about, ...(Til.lang === "uz" ? [] : about.map(Til.say))].join(" ")); return words.every((w) => all.includes(w)); };
function matching() {
  const words = wordsOf(S.find), uses = (v) => v.tags.map((t) => (USES.find((u) => u[0] === t) || ["", ""])[1]);
  return listed().filter((v) => CHIPS[S.chip][1](v) && (!S.age || v.age === S.age) && (!S.timbre || v.tone === S.timbre) && (!S.use || v.tags.includes(S.use))
    && (!words.length || fits(words, v.name, describe(v), ...uses(v), v.real === false ? "effekt" : "")));
}
function badge(v) {
  if (v.cloned) return `<em class="badge real">sizning ovozingiz</em>`;
  if (v.real === false) return `<em class="badge effect">effekt</em>`;
  return `<em class="badge real">${local() ? "haqiqiy ovoz" : "Google ovozi"}</em>`;
}
function drawVoices() {
  const now = S.role ? roleVoice(S.role) : S.set.voice, sys = STATUS ? system() : {};
  $("#find-voice").placeholder = local() ? "Qidirish: tiniq, bosiq, multfilm…" : S.section ? "Qidirish: reklama, yangilik, ayol…" : "Qidirish: yumshoq, bobo, dublaj…";
  const shown = CHIPS.map((c, i) => ({ name: c[0], i, n: listed().filter(c[1]).length })).filter((c) => c.i < 2 || c.n);
  $("#filters").innerHTML = shown.map(({ name, i }) => `<button type="button" data-chip="${i}" aria-pressed="${i === S.chip}">${name}</button>`).join("")
    + (local() ? "" : `<button type="button" class="hop" data-hop>${S.section ? "Google ovozlari" : "Diktorlar"}</button>`);
  const pick = (id, title, list, value, key) => {
    const count = (x) => listed().filter((v) => (key === "tags" ? v.tags.includes(x) : v[key] === x)).length;
    $(id).innerHTML = `<option value="">${title}</option>` + list.map(([k, label]) => `<option value="${esc(k)}" ${k === value ? "selected" : ""}>${esc(label)} (${count(k)})</option>`).join("");
    $(id).classList.toggle("on", Boolean(value));
  };
  pick("#by-age", "Yoshi", AGES, S.age, "age");
  pick("#by-timbre", "Tembri", TIMBRES, S.timbre, "tone");
  pick("#by-use", "Vazifasi", USES, S.use, "tags");
  const list = matching();
  $("#for-role").hidden = !S.role;
  $("#for-role").innerHTML = S.role ? `<b translate="no">${esc(S.role)}</b> uchun ovoz tanlang` : "";
  const meta = (v) => [v.model || (modelChosen() || {}).title || sys.model_name, sys.local ? (STATUS.personal ? "shu kompyuterda" : "saytning oʻz serverida") : "internet orqali", v.own_limit ? "kunlik limiti kichikroq" : "", v.here === false ? "hali yuklanmagan" : "", (v.license || "").replace(/^CC BY /, "CC\u00a0BY\u00a0")];
  let group = "";
  $("#voices").innerHTML = list.length ? list.map((v) => {
    const head = v.group && v.group !== group ? `<li class="voice-group">${esc(group = v.group)}</li>` : "";
    return `${head}<li class="voice ${v.id === now ? "on" : ""}">
      <button type="button" class="icon hear" ${v.preview ? `data-hear="${esc(v.preview)}" data-name="${esc(v.name)}" aria-label="${esc(v.name)}: tinglash"` : `disabled aria-label="${esc(v.name)}: namunasi yoʻq"`}>${icon("play")}</button>
      <button type="button" class="take-it" data-voice="${esc(v.id)}" aria-pressed="${v.id === now}"><b>${esc(v.name)}${badge(v)}</b><span>${esc(describe(v))}</span><small>${esc(meta(v).filter(Boolean).join(", "))}</small></button>
      <button type="button" class="icon star" data-star="${esc(v.id)}" aria-pressed="${S.stars.has(v.id)}" aria-label="${esc(v.name)}: sevimli">${icon("star")}</button></li>`;
  }).join("") : noVoice();
  drawCredit();
  drawHearing();
}
/* Bunday ovoz yoʻq boʻlsa: soxtasi koʻrsatilmaydi, nima bor va haqiqiysini qanday qoʻshish aytiladi */
function noVoice() {
  if (S.chip === 1 && !S.find && !S.age && !S.timbre && !S.use) return `<li class="none">Yulduzchani bosing, yoqqan ovozlar shu yerda yigʻiladi.</li>`;
  const age = AGES.find((a) => a[0] === S.age), words = wordsOf(S.find);
  let text = "Bunday ovoz topilmadi.", more = "";
  const styles = new Map();                                      // «quvnoq», «xursand» — ovoz emas, uslub: shu taklif qilinadi
  if (words.length) {
    for (const t of S.tones) if (fits(words, toneName(t.key), t.label, t.group || "")) styles.set(t.key, toneName(t.key));
    for (const p of S.presets) { const t = p.available && S.tones.find((x) => x.key === p.style || x.write === p.style); if (t && !styles.has(t.key) && fits(words, p.label)) styles.set(t.key, p.label); }
  }
  if (styles.size) {
    text = "Bunday ovoz yoʻq, lekin shunday uslub bor:";
    more = [...styles].slice(0, 6).map(([key, name]) => `<button type="button" class="btn secondary small" data-manner="${esc(key)}">${esc(name)}</button>`).join("");
  } else
  if (age && local()) {
    text = `«${age[1]}» toifasida haqiqiy ovoz hali yoʻq: bu tizimda faqat F1, M1 va Saida bor, ularning yoshi rasman aytilmagan.`;
    if (S.age === "bobo" || S.age === "buvi" || S.age === "katta") more += `<button type="button" class="btn secondary small" data-manner="emotional-elderly">«Keksalarcha» uslubi</button>`;
    if (STATUS.engines.some((e) => !e.local && e.available)) more += `<button type="button" class="btn secondary small" data-go-system>Google personajlari</button>`;
    more += `<p>Haqiqiy ovoz qoʻshish uchun shu odamning yozma roziligi va bir soatcha toza yozuvi kerak: yoʻriqnomasi loyihaning <b>OVOZ_QOSHISH.md</b> faylida.</p>`;
  } else if (age) text = `«${age[1]}» toifasiga aniq mos keladigan ovoz yoʻq: Google ovozlarning yoshini aytmagan.`;
  return `<li class="none"><p>${text}</p>${more}<button type="button" class="link" data-all-voices>Hamma ovozlarni koʻrsatish</button></li>`;
}
function describe(v) {
  const who = { ayol: "ayol", erkak: "erkak", bola: "" }[v.gender] || "";
  return [who, v.note, v.tone && v.tone !== "oʻrta" && !v.note.includes(v.tone) ? `${v.tone} ovoz` : ""].filter(Boolean).join(", ");
}
function roleVoice(name) {
  const r = ((S.check && S.check.roles) || []).find((x) => x.name === name), own = S.set.cast[name];
  return own && voiceOf(own) ? own : r ? r.voice : "";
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
  const lack = models().find((m) => m.voice === id && ["absent", "error"].includes(m.state));
  if (lack && !STATUS.personal) toast("Saida ovozi hali tayyor emas.", "error");
  else if (lack) toast(`Bu ovozni bir marta yuklab olish kerak: ${fmtNum(lack.mb)} MB.`, "info", 7000, { label: "Yuklab olish", run: () => modelDo(lack.key, "POST") });
  drawModelCard();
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
  $("#who-note").translate = roles.length < 2;                 // ismlar tarjima qilinmaydi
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
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.hop !== undefined) {                         // rolga ovoz tanlanayotganda faqat roʻyxat almashadi, butun matnning ovozi emas
      const next = S.section ? "" : DIKTOR;
      if (S.role) { S.section = next; S.chip = 0; drawVoices(); } else switchSystem(next || engine());
      $("#filters").scrollLeft = 0; $("#voices-tab").scrollTop = 0;
      $("#filters button").focus({ preventScroll: true });
      return;
    }
    S.chip = Number(b.dataset.chip);
    const x = $("#filters").scrollLeft;
    drawVoices();
    $("#filters").scrollLeft = x;
    $(`[data-chip="${S.chip}"]`).focus({ preventScroll: true });
    $("#voices-tab").scrollTop = 0;
  });
  $("#find-voice").addEventListener("input", (e) => { S.find = e.target.value; drawVoices(); });
  for (const [id, key] of [["#by-age", "age"], ["#by-timbre", "timbre"], ["#by-use", "use"]]) $(id).addEventListener("change", (e) => { S[key] = e.target.value; drawVoices(); });
  $("#voices").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.allVoices !== undefined) { clearFilters(); drawVoices(); $("#voices-tab").scrollTop = 0; return; }
    if (b.dataset.goSystem !== undefined) { switchSystem(STATUS.engines.find((x) => !x.local && x.available).name); return; }
    if (b.dataset.manner) {
      const v = voiceOf(S.set.voice);
      S.set.tone = b.dataset.manner; S.wholeText = true; changed(); drawTools();
      toast(v && v.plain ? `${v.name} bitta uslubda oʻqiydi. Uslub kerak boʻlsa, F1 yoki M1 ni tanlang.` : `Butun matn «${toneName(b.dataset.manner)}» uslubida oʻqiladi. Ovozning oʻzi oʻsha qoladi.`);
      return;
    }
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

const clearFilters = () => { S.chip = 0; S.find = S.age = S.timbre = S.use = ""; $("#find-voice").value = ""; };

/* Panel kompyuterda yonda turadi, telefonda pastdan chiqadi: ikkalasida bitta element. */
function openPanel(tab, role = "") {
  S.role = tab === "voices" ? role : "";
  S.section = sectionOf(voiceOf(S.role ? roleVoice(S.role) : S.set.voice));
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
  $("#pitch-out").textContent = s.pitch === 0 ? "asl holicha" : s.pitch < 0 ? `pastroq, ${num(-s.pitch, 1)}` : `balandroq, ${num(s.pitch, 1)}`;
  $("#timbre").value = String(s.timbre); fill($("#timbre"));
  $("#timbre-out").textContent = s.timbre === 0 ? (s.pitch && !local() ? "ton bilan birga" : "asl holicha") : s.timbre < 0 ? `yoʻgʻonroq, ${num(-s.timbre, 1)}` : `ingichkaroq, ${num(s.timbre, 1)}`;
  $("#volume").value = String(s.volume); fill($("#volume"));
  $("#volume-out").textContent = s.volume === 0 ? "odatdagi" : s.volume < 0 ? `pastroq, −${num(-s.volume, 0)} dB` : `balandroq, +${num(s.volume, 0)} dB`;
  $("#pace-set").hidden = !local();
  $(`#pace input[value="${s.pace}"]`).checked = true;
  $("#ambience").innerHTML = `<option value="">Yoʻq</option>` + (STATUS ? STATUS.ambience : []).map((a) => `<option value="${esc(a.key)}" ${a.key === s.ambience ? "selected" : ""}>${esc(a.label)}</option>`).join("");
  const bed = STATUS && STATUS.ambience.find((a) => a.key === s.ambience);
  $("#ambience-hear").hidden = !(bed && bed.preview);
  if (bed && bed.preview) $("#ambience-hear").dataset.hear = bed.preview;
  $("#ambience-note").textContent = bed ? `${cap(bed.note)}. Ovozdan alohida trekda turadi.` : "Yomgʻir, dengiz, gulxan: ASMR, ertak va podkast uchun.";
  $("#ambience-level").hidden = !bed;
  $("#ambience-volume").value = String(s.ambienceVolume); fill($("#ambience-volume"));
  $("#ambience-volume-out").textContent = `${Math.round(s.ambienceVolume * 100)}%`;
  $("#effects-set").hidden = !/\[\s*effekt/i.test(text());
  $("#effects-volume").value = String(s.effectsVolume); fill($("#effects-volume"));
  $("#effects-volume-out").textContent = `${Math.round(s.effectsVolume * 100)}%`;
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
  $("#numbers").closest("label").hidden = local();               // lokal model raqamni oʻzi oʻqiy olmaydi: doim soʻz bilan yoziladi
  $("#dialog").checked = s.dialog;
  const own = s.speed !== 1 || (s.pace && local()) || s.pitch !== 0 || s.timbre !== 0 || s.volume !== 0 || s.ambience || s.seconds || s.music || (!s.numbers && !local()) || !s.dialog || s.lexicon.length;
  $("#open-settings").classList.toggle("on", Boolean(own));
  $("#reset").hidden = !own;
  drawModels();
}
function drawLexicon() {
  $("#lexicon").innerHTML = S.set.lexicon.map(([from, to], i) => `<li><input type="text" data-i="${i}" data-k="0" value="${esc(from)}" maxlength="80" placeholder="Yozilishi" aria-label="Yozilishi"><input type="text" data-i="${i}" data-k="1" value="${esc(to)}" maxlength="110" placeholder="Oʻqilishi" aria-label="Oʻqilishi"><button type="button" class="icon" data-del="${i}" aria-label="${esc(from || "Soʻz")}: oʻchirish">${icon("close")}</button></li>`).join("");
}
function setupSettings() {
  const live = (id, key) => $(id).addEventListener("input", () => { S.set[key] = Number($(id).value); changed(); });
  live("#speed", "speed"); live("#pitch", "pitch"); live("#timbre", "timbre"); live("#volume", "volume"); live("#music-volume", "musicVolume");
  live("#ambience-volume", "ambienceVolume"); live("#effects-volume", "effectsVolume");
  $("#pace").addEventListener("change", (e) => { S.set.pace = e.target.value; changed(); });
  $("#ambience").addEventListener("change", (e) => { S.set.ambience = e.target.value; if (hearing === $("#ambience-hear").dataset.hear) $("#preview").pause(); changed(); });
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
    const { engine: name, per, talaffuz, voice, tone, cast, model } = S.set;
    const before = JSON.stringify(S.set);
    S.set = { ...structuredCloneSafe(DEFAULTS), engine: name, per, talaffuz, voice, tone, cast, model };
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
const snapshot = () => ({ text: text(), set: JSON.stringify(S.set), project: S.project });
async function restore(was) {
  const set = JSON.parse(was.set);
  if (set.engine && set.engine !== engine()) await useSystem(set.engine);
  S.set = set;
  replaceText(was.text);
  S.project = was.project;
  drawEverything(); drawShelf();
}
/* Endi bu boshqa matn: «Saqlash» ochilgan loyihaning ustiga yozib yubormasin */
function leaveProject() { if (S.project) { S.project = null; drawShelf(); } }
function replaceText(next, set, message, before = snapshot()) {
  leaveProject();
  if (set) { S.set = { ...S.set, ...set }; S.ownLength = false; drawLexicon(); drawSpeech(); }
  $("#text").value = next;
  S.check = null; S.role = "";
  save(); drawSettings(); drawTools(); drawCheck(); onText(); drawRows(true);
  clearTimeout(checkTimer); check();
  if (message) {
    toast(message, "info", 6000, before.text.trim() ? { label: "Qaytarish", run: () => restore(before) } : null);
  }
  if (S.voices.length) drawVoices();
}
/* Endi bu boshqa matn: eski audiodan qolgan «talaffuz tanlanmagan» holati unga oʻtmaydi */
const anew = () => ({ talaffuz: S.set.talaffuz || DEFAULTS.talaffuz });
async function openFile(file) {
  if (file.size > 10 * 1024 * 1024) { toast("Fayl juda katta: 10 MB dan oshmasin.", "error"); return; }
  toast("Fayl ochilyapti…", "info", 120000);
  try {
    const got = await upload("/api/document", file);
    replaceText(got.text, anew(), got.cut ? "Fayl ochildi. Uzun boʻlgani uchun oxiri kesildi." : "Fayldagi matn ochildi.");
  } catch (e) { toast(e.message, "error", 7000); }
}
/* Namuna matnlar. Har birining tayyor audiosi bor: uni eshitish uchun hech narsa kutilmaydi. */
function drawStarts() {
  const ready = (STATUS && S.catalogs[engine()] && S.catalogs[engine()].examples) || {};
  $("#start-row").innerHTML = starts().map((s, i) => {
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
    const s = starts()[Number(b.dataset.start)];
    replaceText(s.text, { ...anew(), voice: s.voice || S.set.voice, tone: "", cast: { ...s.cast } });
    window.scrollTo({ top: 0 });
  });
  $("#clear").addEventListener("click", () => { replaceText("", { ...anew(), tone: "", cast: {} }, "Matn tozalandi."); if (wide.matches && S.view === "matn") ta.focus(); });
  $("#open-file").addEventListener("click", () => $("#file").click());
  $("#file").addEventListener("change", (e) => { const f = e.target.files[0]; e.target.value = ""; if (f) openFile(f); });
  let timer = 0;
  window.addEventListener("resize", () => { clearTimeout(timer); timer = setTimeout(() => { grow(); redraw(); }, 120); });
}

/* ====================================================================== asosiy tugma va fondagi ish */
const VOICE_FAULTS = ["voice", "limit_day"];                    // boshqa ovoz tanlansa, oʻzi yoʻqoladigan xatolar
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
  if (t.length > maxChars()) { fault(`Matn ${fmtNum(t.length)} belgi, koʻpi bilan ${fmtNum(maxChars())} belgi boʻlsin. Matnni qismlarga boʻlib oʻqiting.`); S.textFault = "long"; return; }
  const again = S.result && !S.result.demo && sameAs(S.result);
  await run(null, again ? ["*"] : [], again ? S.result.id : baseId());
}

/* Toʻxtatib, darhol qayta bosilsa, server xuddi oʻsha ishni qaytaradi: birinchi soʻrovning kechikkan javobi uni oʻchirib yubormasin */
function dropLate(ids) {
  if (S.job && !S.job.id) { S.job.late = [...(S.job.late || []), ...ids]; return; }
  for (const id of ids) if (!S.job || S.job.id !== id) api(`/api/jobs/${id}`, { method: "DELETE" }).catch(() => {});
}
/* Ish ketayotganda matn yoki sozlama oʻzgardimi: suhbat rollari tekshiruvdan keyin oʻzi toʻladi, shuning uchun hisobga olinmaydi */
const stamp = () => JSON.stringify({ ...request(), speakers: 0 });

async function run(req, redo, base) {
  fault("");
  closeTray(); closeSheet();
  $("#text").blur();
  $("#preview").pause(); $("#audio").pause();
  // boshqa eski audioning bitta gapi qayta oʻqitilsa, hozirgi matnning unga aloqasi yoʻq; oldin «eskisi» deyilgan boʻlsa, shundayligicha qoladi
  const sent = !req || (S.matched === S.result.id && sameAs(S.result)) ? stamp() : S.matched === S.result.id ? "eski" : "";
  const mine = S.job = { state: "starting", seen: Date.now(), elapsed: 0, eta: 10, title: headline(req && req.text ? req.text : text()), sent };
  weave();
  try {
    if (S.uploading) await S.uploading;
    if (mine.stopped) return;
    const job = await api("/api/jobs", { json: { ...(req || request()), base, redo } });
    if (!mine.stopped) follow(job);
    dropLate([...(mine.late || []), ...(mine.stopped ? [job.id] : [])]);
  } catch (e) {
    if (mine.stopped) { dropLate(mine.late || []); return; }
    S.job = null;
    dropLate(mine.late || []);
    restoreResult();
    fault(e.code === "offline" ? "Internet uzildi. Matningiz saqlangan. Ulanib, qayta bosing." : e.message);
    if (VOICE_FAULTS.includes(e.code)) S.textFault = "voice";
    if (e.code === "model" && !$("#model-card").hidden) $("#model-card").scrollIntoView({ block: "center", behavior: calmMotion.matches ? "auto" : "smooth" });
  }
}

function follow(job) {
  const old = S.job || {};
  S.job = { ...job, seen: Date.now(), shown: old.id === job.id ? old.shown : 0, sent: old.sent };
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
    S.job = { ...job, seen: Date.now(), shown: S.job.shown, sent: S.job.sent };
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
  const sent = S.job && S.job.sent;
  S.job = null;
  S.partial = null;
  store("ish", "");
  if (!job.result) { restoreResult(); fault("Audio saqlanmadi. Qayta bosing."); return; }
  // matn yoki sozlama shu orada oʻzgargan: bu audio eskisi ekani aytiladi (sahifa qayta ochilgan boʻlsa, nima yuborilgani yoʻq: matnning oʻzi solishtiriladi)
  if (sent === undefined ? !sameAs(job.result) : sent && sent !== stamp()) S.matched = job.result.id;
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
  if (saved) { S.partial = job.id; check(); }
  restoreResult();
  if (job.restarted) { fault(`Server yangilandi. ${saved} ta gap tayyor: «Ovozlashtirish»ni bossangiz, qolganidan davom etadi.`); return; }
  if (job.state === "stopped") { toast(saved ? `Toʻxtatildi. Tayyor boʻlgan ${saved} ta gap saqlandi.` : "Toʻxtatildi."); return; }
  const e = job.error || { text: "Kutilmagan xato. Qayta bosing." };
  fault(e.text + (saved ? ` ${saved} ta gap tayyor, davom ettirsangiz qayta oʻqilmaydi.` : ""));
  if (VOICE_FAULTS.includes(e.code)) S.textFault = "voice";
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
  if (first) { $("#result-title").translate = false; $("#result-title").textContent = S.job.title || headline(text()); }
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
  $("#result-title").translate = Boolean(res.demo);
  $("#result-title").textContent = res.demo ? "Namuna: shunday chiqadi" : res.title;
  $("#save-mp3").href = `${res.audio}?yuklash=1`; $("#save-mp3").download = `${res.name}.mp3`;
  $("#save-srt").href = `${res.srt}?yuklash=1`; $("#save-srt").download = `${res.name}.srt`;
  $("#save-wav").href = `${res.wav}?yuklash=1`; $("#save-wav").download = `${res.name}.wav`;
  const wavMax = 60 * ((STATUS && STATUS.wav_minutes) || 15);
  $("#save-wav").hidden = res.duration > wavMax;
  $("#save-ogg").hidden = !res.ogg;
  if (res.ogg) { $("#save-ogg").href = `${res.ogg}?yuklash=1`; $("#save-ogg").download = `${res.name}.ogg`; }
  for (const [id, key, end] of [["#save-voice", "ovoz", "ovoz"], ["#save-bed", "fon", "fon"], ["#save-raw", "asl", "asl"]]) {
    $(id).hidden = !res.ogg || res.duration > wavMax || (key !== "asl" && !res.tracks);
    if (res.wav) { $(id).href = `${res.wav}?yuklash=1&trek=${key}`; $(id).download = `${res.name}_${end}.wav`; }
  }
  S.shareFile = null;
  drawEar();
  const notes = (res.notes || []).filter((n) => !n.key && !(n.code === "sum" && !$("#ear-offer").hidden));      // taklifning oʻzida ham shu gap bor
  $("#notes").hidden = !notes.length;
  $("#notes").innerHTML = notes.map((n) => `<p>${esc(n.text)}</p>`).join("");
  if (!res.demo) store("oxirgi", res.id);
  drawLines(); drawVariants(); redraw(); onTime(); drawGo();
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
    const how = l.tone || (tone ? tone.label : "");
    const small = `${l.speaker ? `<span translate="no">${esc(l.speaker)}</span>` : ""}${l.speaker && how ? ", " : ""}${esc(how)}`;
    return `<li data-i="${i}" style="--thread:var(${THREADS[thread(res, i)]})"><button type="button" class="say" data-at="${i}"><span translate="no">${esc(l.text)}</span>${small ? `<small>${small}</small>` : ""}${l.warn ? `<small class="warn">${esc(l.warn)}</small>` : ""}</button><button type="button" class="icon" data-redo="${i}" aria-label="Shu gapni qayta oʻqitish" title="Shu gapni qayta oʻqitish">${icon("redo")}</button></li>`;
  }).join("");
  const rest = res.lines.length - limit;
  $("#all-lines").hidden = rest <= 0;
  if (rest > 0) $("#all-lines").textContent = `Yana ${rest} ta gapni koʻrsatish`;
}

/* Variantlarni solishtirish: shu matnning hamma variantlari. Bosilganda oʻsha gapdan davom etadi. */
function drawVariants() {
  const res = S.result, box = $("#variants");
  const same = !res || res.demo || !S.mine ? [] : S.mine.items.filter((x) => x.root === res.root).sort((x, y) => x.version - y.version).slice(-6);
  box.hidden = same.length < 2;
  if (box.hidden) { box.innerHTML = ""; return; }
  const differ = new Set(same.map((x) => x.voice)).size > 1;                // ovozi bir xil boʻlsa, davomiyligi yoziladi
  box.innerHTML = `<span>Solishtirish</span>` + same.map((x) => `<button type="button" data-variant="${x.id}" aria-pressed="${x.id === res.id}" aria-label="${x.version}-variant, ${esc(x.voice)}">${x.version}<small>${differ ? esc(x.voice) : clock(x.duration)}</small></button>`).join("");
}
async function useVariant(id) {
  const audio = $("#audio"), old = S.result, was = !audio.paused, t = audio.currentTime;
  if (S.job || !old || id === old.id) return;
  const i = Math.max(0, old.lines.findIndex((l) => t < l.end)), turn = ++takeTurn;
  try {
    const res = await api(`/api/history/${id}`);
    if (turn !== takeTurn || S.job) return;
    audio.pause();
    showResult(res);
    const line = res.lines.length === old.lines.length ? res.lines[i] : null;
    seek(t <= 0.05 ? 0 : line ? line.start : (t / old.duration) * res.duration, was);
    $(`[data-variant="${id}"]`).focus({ preventScroll: true });
  } catch (e) { toast(e.message, "error"); loadMine(); }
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
  $("#variants").addEventListener("click", (e) => { const b = e.target.closest("[data-variant]"); if (b) useVariant(b.dataset.variant); });
  audio.addEventListener("timeupdate", () => { if (S.stopAt && audio.currentTime >= S.stopAt) { S.stopAt = 0; audio.pause(); } });
  audio.addEventListener("pause", () => { S.stopAt = 0; });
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
  try { await navigator.clipboard.writeText(url); toast("Havola nusxalandi. Uni olgan odam audioni tinglay oladi."); } catch (e) { window.prompt(Til.say("Havolani nusxalang:"), url); }
}

/* ====================================================================== ovozlarim */
/* Sekin internetda javoblar soʻralgan tartibda kelmaydi: kechikkan eski roʻyxat yangisini yopib qoʻymasin (oʻrniga null) */
function newest(ask) {
  let asked = 0, shown = 0;
  return async () => { const turn = ++asked, got = await ask(); return turn < shown ? null : (shown = turn, got); };
}
const askMine = newest(() => api("/api/history"));
async function loadMine() {
  let got;
  try { got = await askMine(); } catch (e) { return; }
  if (!got) return;
  S.mine = got;
  S.limit = got.limit;
  drawMine();
  drawVariants();
}
function drawMine() {
  const items = S.mine.items, words = wordsOf(S.findMine);
  drawShelf();
  $("#mine-note").textContent = S.shelf === "loyiha" ? "Loyihada matn, ovozlar va hamma sozlamalar saqlanadi."
    : STATUS.personal ? "Hamma audio shu kompyuterda saqlanadi. Joy tugasa, eng eskisi oʻzi oʻchadi." : `Har bir audio ${S.mine.keep_days} kun saqlanadi va faqat shu brauzerda koʻrinadi.`;
  const groups = new Map();
  for (const it of items) groups.set(it.root, [...(groups.get(it.root) || []), it]);
  const row = (it, older) => `<li class="${older ? "older" : ""}"><div class="take ${S.result && S.result.id === it.id ? "now" : ""}" data-id="${it.id}">
      <button type="button" class="icon" data-hear="${esc(it.audio)}" data-name="${esc(it.title)}" aria-label="${esc(it.title)}: tinglash">${icon("play")}</button>
      <button type="button" class="open" data-open="${it.id}"><b translate="no">${esc(it.title)}</b><small>${esc(it.voice)}, ${clock(it.duration)}, ${day(it.created)}${it.version > 1 ? `, ${it.version}-variant` : ""}</small></button>
      <button type="button" class="icon" data-more="${it.id}" aria-expanded="${S.mineOpen === it.id}" aria-label="${esc(it.title)}: amallar">${icon("more")}</button></div>
      ${S.mineOpen === it.id ? `<div class="take-more">
        <button type="button" class="link" data-edit="${it.id}">${icon("edit")}<span>Tahrirlash</span></button>
        <a class="link" href="${esc(it.audio)}?yuklash=1" download="${esc(it.name)}.mp3">${icon("down")}<span>Yuklab olish</span></a>
        <button type="button" class="link" data-send="${it.id}">${icon("share")}<span>Ulashish</span></button>
        <button type="button" class="link" data-del="${it.id}">${icon("trash")}<span>Oʻchirish</span></button></div>` : ""}</li>`;
  const all = [...groups.values()], fit = words.length ? all.filter((g) => g.some((it) => words.every((w) => plain(`${it.title} ${it.voice}`).includes(w)))) : all;
  const rest = fit.length - S.mineShown, loyiha = S.shelf === "loyiha";
  $("#mine-find").hidden = !S.findMine && (loyiha ? (S.projects || []).length : all.length) <= 8;
  $("#mine-more").hidden = loyiha || rest <= 0;
  $("#mine-more").textContent = `Yana ${fmtNum(Math.max(0, rest))} ta audio bor: koʻrsatish`;
  $("#mine-list").innerHTML = fit.length ? fit.slice(0, S.mineShown).map((g) => row(g[0], false)
    + (g.length > 1 ? (S.groupOpen === g[0].root ? g.slice(1).map((x) => row(x, true)).join("") : `<li class="older"><button type="button" class="link" data-group="${g[0].root}">Oldingi ${g.length - 1} ta varianti</button></li>`) : "")).join("")
    : `<li class="none">Bunday audio topilmadi.</li>`;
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
      const r = res.request, was = snapshot(), away = await joinSystem(r.engine), own = r.engine === "gapiring";
      const chosen = { voice: r.voice, cast: { ...Object.fromEntries(res.roles.map((x) => [x.name, x.voice])), ...r.speakers } }, gone = dropLost(chosen);
      replaceText(r.text, { talaffuz: r.talaffuz || "", voice: chosen.voice || S.set.voice, tone: S.tones.some((t) => t.key === r.style) ? r.style : "", swap: null, speed: r.speed, pitch: r.pitch, seconds: r.seconds || 0,
        pace: r.pace || "", timbre: r.timbre == null ? 0 : own ? r.timbre : r.timbre - r.pitch, ambience: r.ambience || "", ambienceVolume: r.ambience_volume ?? 0.3, effectsVolume: r.effects_volume ?? 0.6, volume: r.voice_volume || 0, model: r.model || S.set.model, dialog: r.dialog !== false, cast: chosen.cast, numbers: r.read_numbers,
        lexicon: Object.entries(r.lexicon), music: r.music_id ? { id: r.music_id, name: r.music_name || "musiqa" } : null, musicVolume: r.music_volume }, `Matn va sozlamalar ochildi.${away || gone}`, was);
      drawEverything();
      window.scrollTo({ top: 0, behavior: calmMotion.matches ? "auto" : "smooth" });
    } else reveal();
  } catch (e) { toast(e.message, "error"); loadMine(); }
}
function setupMine() {
  $("#find-mine").addEventListener("input", (e) => { S.findMine = e.target.value; S.mineShown = PAGE; drawMine(); });
  $("#mine-more").addEventListener("click", () => {
    const n = $$("#mine-list .open").length;
    S.mineShown += PAGE;
    drawMine();
    const next = $$("#mine-list .open")[n];                      // klaviatura bilan ishlayotgan odam yangi qatordan davom etadi
    if (next) next.focus({ preventScroll: true });
  });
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
      if (!window.confirm(Til.say("Bu audio butunlay oʻchiriladi va havolasi ishlamay qoladi. Oʻchirilsinmi?"))) return;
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

/* ====================================================================== ovoz boʻlimi: Gapiring, Google yoki Diktorlar */
function places() {
  return STATUS.engines.flatMap((e) => (e.local ? [{ key: e.name, e, name: e.label, what: `${e.voices} ta ovoz: yoshlar, bolalar, keksalar, dublaj`, how: !e.available ? "hali oʻrnatilmagan" : STATUS.personal ? "bepul, cheksiz, shu kompyuterda" : "bepul, saytning oʻz serverida" }]
    : !e.announcers ? [{ key: e.name, e, name: e.label, what: "internet orqali", how: e.available ? "" : "kalit kiritilmagan" }]
    : [{ key: e.name, e, name: "Google", what: `${e.voices} ta ovoz: yoshlar, bolalar, keksalar, dublaj`, how: e.available ? "internet orqali, kunlik limiti bor" : "kalit kiritilmagan" },
      { key: DIKTOR, e, name: "Diktorlar", what: `${e.announcers} ta ovoz: diktorlar, bolalar, keksalar, dublaj`, how: e.available ? "Google orqali, kunlik limiti bor" : "kalit kiritilmagan" }]));
}
function drawSystems() {
  const box = $("#systems"), list = places();
  box.hidden = list.length < 2;
  box.classList.toggle("three", list.length > 2);
  if (box.hidden) return;
  box.innerHTML = list.map(({ key, e, name, what, how }) => {
    const on = key === place();
    return `<button type="button" role="radio" aria-checked="${on}" tabindex="${on ? 0 : -1}" data-system="${esc(key)}" class="${e.available ? "" : "off"}">
      <b>${esc(name)}</b><span>${what}</span><small>${how}</small></button>`;
  }).join("");
}
/* Saqlangan ovoz bu saytda umuman boʻlmasligi mumkin: oʻrniga boshqasi qoʻyiladi, lekin bu aytiladi. Vaqtincha ishlamayotgan diktorga tegilmaydi (voiceOf) */
function dropLost(set) {
  const chosen = Object.entries(set.cast || {}), gone = [set.voice, ...chosen.map((x) => x[1])].some((id) => id && !voiceOf(id));
  if (!gone) return "";
  if (!voiceOf(set.voice)) set.voice = "";
  set.cast = Object.fromEntries(chosen.filter(([, id]) => voiceOf(id)));
  return " Saqlangan ovoz hozir yoʻq, oʻrniga boshqasi qoʻyildi.";
}
const tellLost = (gone) => { if (gone) toast(gone.trim(), "info", 9000, { label: "Ovozlar", run: () => openPanel("voices") }); };
/* Tizimga oʻtadi: matn qoladi, ovoz va uslub esa har bir tizimning oʻziniki boʻladi. */
async function useSystem(name) {
  if (!S.catalogs[name]) {
    const got = await api(`/api/voices?engine=${name}`);
    const rows = got.voices.map((v) => ({ tags: [], note: "", tone: "", ...v }));
    S.catalogs[name] = { ...got, voices: rows };
  }
  const old = S.set.engine, set = S.set, now = S.catalogs[name];
  if (old && old !== name) set.per = { ...set.per, [old]: { voice: set.voice, tone: set.tone, cast: set.cast } };
  if (old !== name) {
    // eski sozlamalarda (bitta tizimli saytdan) ovoz qaysi tizimniki ekani yozilmagan
    const mine = set.per[name] || (!old && now.voices.some((v) => v.id === set.voice) ? { voice: set.voice, tone: set.tone, cast: set.cast } : {});
    Object.assign(set, { engine: name, voice: mine.voice || "", tone: mine.tone || "", cast: mine.cast || {} });
    S.preset = ""; S.role = "";
  }
  S.voices = now.voices;
  S.presets = now.presets || [];
  S.sounds = now.sounds || STATUS.emotions.events;
  S.tones = now.styles && now.styles.length ? now.styles : STATUS.emotions.emotions.map((e) => ({ ...e, write: e.key }));
  S.speech = now.speech || {};
  S.names = now.names || {};                                   // boshqa tizimda yozilgan belgi ham taniladi
  const gone = dropLost(set);
  if (!voiceOf(set.voice)) set.voice = now.default || (S.voices[0] || {}).id || "";
  S.section = sectionOf(voiceOf(set.voice));
  if (set.tone && !S.tones.some((t) => t.key === set.tone)) set.tone = "";
  clearFilters();
  save();
  return gone;
}
/* Audio yoki loyiha boshqa tizimda tayyorlangan: oʻsha tizimga oʻtadi. U hozir ishlamasa, matn shu tizimda qoladi va bu aytiladi. */
async function joinSystem(name) {
  if (!name || name === engine()) return "";
  const target = STATUS.engines.find((e) => e.name === name);
  if (target && target.available) { await useSystem(name); return ""; }
  return ` ${name === "gapiring" ? "Gapiring" : "Google"} hozir ishlamaydi: ${(voiceOf(S.set.voice) || { name: "boshqa" }).name} ovozi qoldi.`;
}
async function switchSystem(name) {
  const to = places().find((p) => p.key === name), target = to && to.e, section = name === DIKTOR ? DIKTOR : "";
  if (!target || name === place()) return;
  if (!target.available) {
    toast(target.local ? `Gapiring hali ishlamaydi: ${target.trouble}. Oʻrnatish buyrugʻini qayta ishga tushiring.` : "Google ovozlari uchun bepul Gemini kaliti kerak: uni .env faylidagi GEMINI_API_KEY ga yozing.", "info", 8000);
    return;
  }
  let gone = "";
  S.set.picked = { ...S.set.picked, [place()]: S.set.voice };        // har boʻlimda oxirgi tanlangan ovoz esda qoladi
  if (target.name !== engine()) try { gone = await useSystem(target.name); } catch (e) { toast(e.message, "error"); return; }
  S.section = section;
  if (sectionOf(voiceOf(S.set.voice)) !== section) {
    const before = voiceOf(S.set.picked[name]), all = S.voices.filter((v) => !v.hidden && sectionOf(v) === section);
    const first = before && sectionOf(before) === section ? before : all.find((v) => !v.own_limit) || all[0];
    if (first) S.set.voice = first.id;
  }
  clearFilters();
  save();
  S.check = null;
  $("#preview").pause();
  fault("");
  drawEverything();
  check();
  if (S.result && S.result.demo) { S.result = null; $("#result").hidden = true; showDemo(); }
  tellLimit(); tellLost(gone);
  say(section ? "Diktorlar tanlandi" : `${target.local ? "Gapiring" : "Google"} ovozlari tanlandi`);
}
const tellLimit = () => { if (S.limit && !S.limit.voice && !S.job && !local()) fault(`Bugungi limit tugagan. Yangi limit soat ${hour(S.limit.until)} da ochiladi.`, true); };
function drawEverything() {
  if (!S.role) S.section = sectionOf(voiceOf(S.set.voice));
  drawSystems(); drawSpeech(); drawStarts(); drawTools(); if (S.tray) drawTray(); drawVoices(); drawWho(); drawSettings(); drawLexicon(); drawHome(); drawCheck(); onText(); drawRows(true);
}
/* Bir matn ikki xil aytiladi: diktordek (yozilganidek) yoki Toshkentda gaplashilgandek */
function drawSpeech() {
  const now = S.set.talaffuz;
  $("#speech").hidden = !S.ready;
  $$("#speech input").forEach((x) => { x.checked = x.value === now; });
  $("#speech-note").textContent = SPEECH[now];
}
function setupSpeech() {
  $("#speech").addEventListener("change", (e) => {
    S.set.talaffuz = e.target.value;
    drawSpeech(); changed();
    if (S.tray) drawTray();
    say(SPEECH[S.set.talaffuz]);
  });
}
function setupSystems() {
  const box = $("#systems");
  box.addEventListener("click", (e) => { const b = e.target.closest("[data-system]"); if (b && S.ready) switchSystem(b.dataset.system).then(() => { const on = $("#systems [aria-checked=true]"); if (on) on.focus({ preventScroll: true }); }); });
  box.addEventListener("keydown", (e) => {
    if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key)) return;
    e.preventDefault();
    const all = $$("[data-system]", box), i = all.indexOf(document.activeElement);
    all[(i + (e.key === "ArrowLeft" || e.key === "ArrowUp" ? all.length - 1 : 1)) % all.length].click();
  });
}

/* ====================================================================== ishga tushirish */
async function connect() {
  let gone = "";
  $("#offline").hidden = true;
  try {
    await loadStatus();
    const usable = STATUS.engines.filter((e) => e.available);
    if (!STATUS.features.studio) throw new Error("Ovozlashtirish hali sozlanmagan: sayt egasi kalit qoʻshishi kerak.");
    gone = await useSystem((usable.find((e) => e.name === S.set.engine) || usable.find((e) => e.name === STATUS.default_engine) || usable[0]).name);
    store("shaxsiy", STATUS.personal ? "1" : "");
  } catch (e) {
    const home = (e.code === "offline" || [502, 503, 504].includes(e.status)) && store("shaxsiy");
    $("#offline p").textContent = home ? "Server oʻchiq: kompyuterda «Oʻzbek Ovoz» dasturini oching, keyin qayta ulaning. Matningiz shu yerda saqlangan." : e.message;
    $("#offline").hidden = false;
    return;
  }
  S.ready = true;
  drawEverything();
  await loadMine();
  loadProjects();
  const running = (S.mine && S.mine.active[0]) || (store("ish") ? { id: store("ish"), state: "queued" } : null);
  const last = store("oxirgi");
  if (last && S.mine && S.mine.items.some((x) => x.id === last)) {
    try { const res = await api(`/api/history/${last}`); if (!S.job) showResult(res); } catch (e) { /* muddati tugagan */ }
  }
  if (running && !S.job) follow(running);
  if (!S.result && !S.job) showDemo();
  tellLimit(); tellLost(gone);
}
async function showDemo() {
  const name = local() ? "gapiring" : "namuna";
  try {
    const demo = await api(`/static/namuna/${name}.json`);
    if (!S.result && !S.job) showResult({ ...demo, id: "namuna", demo: true, audio: `/static/namuna/${name}.mp3`, srt: "", wav: "", ogg: "", roles: demo.roles || [], notes: [] });
  } catch (e) { /* namuna boʻlmasa ham sahifa ishlaydi */ }
}

function startPage() {
  load();
  setupSystems(); setupSpeech(); setupTools(); setupText(); setupCheck(); setupVoices(); setupPanel(); setupSettings(); setupGo(); setupResult(); setupMine(); setupHearing(); setupWorkshop();
  $("#offline button").addEventListener("click", connect);
  const ownDraft = () => { try { return sessionStorage.getItem("ovoz.draft"); } catch (e) { return null; } };
  $("#text").value = $("#text").value || (ownDraft() ?? store("draft") ?? "");
  $("#starts").hidden = Boolean(text());
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});      // ilova qilib oʻrnatish uchun
  connect();
}
