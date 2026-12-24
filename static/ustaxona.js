/* Studiyaning qoʻshimcha asboblari: qatorlar koʻrinishi, loyihalar va shu kompyuterdagi model fayllari. */
"use strict";

/* ====================================================================== qatorlar
   Matnning oʻzi bitta: bu yerda har bir qator alohida karta boʻlib koʻrinadi, oʻzgargan narsa matnga yoziladi. */
const PACES = [["", "Oddiy tezlik"], ["sekin", "Sekin"], ["tez", "Tez"], ["0.8", "0,8×"], ["0.9", "0,9×"], ["1.1", "1,1×"], ["1.25", "1,25×"], ["1.5", "1,5×"]];
const GAINS = [["", "Balandlik"], ["baland", "Baland"], ["balandroq", "Balandroq"], ["pastroq", "Pastroq"], ["past", "Past"]];
const R = { from: "", draft: null, playing: -1, order: () => 0 };
/* Qatorlar shulardan chiziladi: biri oʻzgarsa, qayta chiziladi */
const rowsKey = () => JSON.stringify([Til.lang, text(), engine(), S.set.voice, S.set.tone, S.set.talaffuz, S.set.dialog, ((S.check && S.check.roles) || []).map((r) => [r.name, roleVoice(r.name)])]);

function optionList(items, chosen) {
  return items.map(([value, label, , own]) => `<option value="${esc(value)}" ${value === chosen ? "selected" : ""}${own ? " translate=\"no\"" : ""}>${esc(label)}</option>`).join("");
}
function grouped(items, chosen) {
  const groups = [...new Set(items.map((x) => x[2] || ""))];
  return groups.map((g) => {
    const inside = optionList(items.filter((x) => (x[2] || "") === g), chosen);
    return g ? `<optgroup label="${esc(g)}">${inside}</optgroup>` : inside;
  }).join("");
}
const speakerOf = (x) => (NAME.exec(x.head) || ["", ""])[1];
/* Qatorda yozilgan nom roʻyxatdagi ovoz yoki uslubga aylanadi (matnga qoʻlda yozilgan boʻlsa ham) */
const sameVoice = (name) => (S.voices.find((v) => plain(v.id) === plain(name) || plain(v.name) === plain(name)) || {}).id || "";
const sameTone = (name) => (plain(name) === "oddiy" ? "oddiy" : S.names[plain(name)] || "");

function rowHtml(line, i) {
  const x = readLine(line), who = speakerOf(x);
  const role = S.set.dialog && who && ((S.check && S.check.roles) || []).some((r) => plain(r.name) === plain(who));
  const main = voiceOf(S.set.voice) || { name: "" }, own = role ? voiceOf(roleVoice(who)) : null;
  // rolning ismi tarjima qilinmaydi, ovozning nomi esa shu yerda tarjima boʻladi
  const voices = [["", role ? `${who}: ${own ? Til.say(own.name) : ""}` : `Umumiy: ${main.name}`, "", role], ...S.voices.map((v) => [v.id, `${v.name}${v.real === false ? " (effekt)" : ""}`, v.group])];
  const voice = x.voice && sameVoice(x.voice), lost = x.voice && !voice && Object.entries(missing()).find((m) => m.some((n) => plain(n) === plain(x.voice)));
  if (x.voice && !voice) voices.splice(1, 0, [x.voice, lost ? `${lost[1]}: hozir ishlamayapti` : `${x.voice}: bu tizimda yoʻq`]);
  const usual = usualTone();
  const tones = [["", `Umumiy: ${toneName(S.set.tone || (usual && usual.key)) || "oddiy"}`], ...S.tones.map((t) => [t.write, t.group ? cap(t.write) : t.label, t.group])];
  const tone = x.tone && sameTone(x.tone);
  if (tone === "oddiy") tones.splice(1, 0, ["oddiy", "Oddiy"]);
  if (x.tone && !tone) tones.splice(1, 0, [x.tone, `${cap(x.tone)}: bu tizimda yoʻq`]);
  const pace = x.pace ? plain(x.pace) : x.rate ? String(parseFloat(x.rate.replace(",", "."))) : "";
  const paces = PACES.some((p) => p[0] === pace) ? PACES : [...PACES, [pace, `${pace.replace(".", ",")}×`]];
  const gain = plain(x.gain).replace("db", ""), gains = GAINS.some((g) => g[0] === gain) ? GAINS : [...GAINS, [gain, `${x.gain.replace(/\s*d[bB]$/, "")} dB`]];
  const color = THREADS[(role ? S.check.roles.findIndex((r) => plain(r.name) === plain(who)) : R.order(i)) % 4];
  return `<li class="row-card" data-line="${i}" style="--thread:var(${color})">
      <div class="row-sets">
        <select data-k="voice" aria-label="Shu qatorning ovozi">${grouped(voices, x.voice ? voice || x.voice : "")}</select>
        <select data-k="tone" aria-label="Shu qatorning uslubi">${grouped(tones, x.tone ? tone || x.tone : "")}</select>
        <select data-k="pace" aria-label="Shu qatorning tezligi">${optionList(paces, pace)}</select>
        <select data-k="gain" aria-label="Shu qatorning balandligi">${optionList(gains, gain)}</select>
      </div>
      <textarea data-k="body" rows="1" spellcheck="false" aria-label="${who ? esc(who) : "Matn"}">${esc((who ? `${who}: ` : "") + x.body)}</textarea>
      <div class="row-do">
        <button type="button" class="link" data-do="hear"><svg class="i" aria-hidden="true"><use href="#i-play"/></svg><span>Eshitish</span></button>
        <button type="button" class="icon" data-do="up" aria-label="Yuqoriga surish">${icon("up")}</button>
        <button type="button" class="icon" data-do="down" aria-label="Pastga surish">${icon("lower")}</button>
        <button type="button" class="icon" data-do="add" aria-label="Pastiga qator qoʻshish">${icon("plus")}</button>
        <button type="button" class="icon" data-do="del" aria-label="Qatorni oʻchirish">${icon("trash")}</button>
      </div></li>`;
}
function drawRows(force = false) {
  const box = $("#rows"), on = S.view === "qator";
  if (!on || (!force && R.from === rowsKey())) return;
  const lines = text().split("\n"), full = lines.map((l, i) => [l, i]).filter(([l]) => l.trim());
  R.order = (i) => full.findIndex((x) => x[1] === i);
  R.from = rowsKey();
  const at = document.activeElement, card = at && at.closest && at.closest(".row-card");
  const back = card ? [card.dataset.line, at.dataset.k || at.dataset.do, at.selectionStart] : null;
  $("ul", box).innerHTML = (full.length ? full : [["", 0]]).map(([l, i]) => rowHtml(l, i)).join("");
  $$("textarea", box).forEach(fitRow);
  if (back) {
    const again = $(`[data-line="${back[0]}"] [data-k="${back[1]}"], [data-line="${back[0]}"] [data-do="${back[1]}"]`, box);
    if (again) { again.focus({ preventScroll: true }); if (back[2] !== undefined && again.setSelectionRange) again.setSelectionRange(back[2], back[2]); }
  }
  if (R.playing >= 0) rowFace(R.playing, "on");
  if (R.draft) rowFace(R.draft.line, "wait");
}
function fitRow(ta) { ta.style.height = "auto"; ta.style.height = `${ta.scrollHeight + 2}px`; }
function putLines(lines, redraw) {
  const next = lines.join("\n");
  $("#text").value = next;
  if (!redraw) R.from = rowsKey();                             // yozib turgan maydon qayta chizilmaydi
  onText();
  if (redraw) drawRows(true);
}
function rowChanged(card, key, value) {
  const lines = text().split("\n"), i = Number(card.dataset.line), x = readLine(lines[i] || "");
  if (R.draft && R.draft.line === i) stopDraft();              // eski matn endi kerak emas
  if (key === "body") {
    const parts = value.split("\n"), first = readLine(parts[0]);
    // belgilar maydonning oʻzida ham yozilishi mumkin: yozilgani olinadi, qolgani eskisidan qoladi
    const next = { ...x, head: first.head, body: first.body };
    for (const k of ["voice", "tone", "pace", "rate", "gain"]) if (first[k]) next[k] = first[k];
    lines.splice(i, 1, writeLine(next), ...parts.slice(1).map((l) => (NAME.test(l.trim()) ? l : writeLine({ ...next, body: l }))));      // oʻz ismi bilan qoʻyilgan qator oʻzicha qoladi
    putLines(lines, parts.length > 1);
    if (parts.length > 1) { const n = $(`#rows [data-line="${i + parts.length - 1}"] textarea`); if (n) { n.focus(); n.setSelectionRange(speakerOf(next) ? speakerOf(next).length + 2 : 0, speakerOf(next) ? speakerOf(next).length + 2 : 0); } }
    return;
  }
  const who = speakerOf(x);
  if (key === "voice") {
    const role = S.set.dialog && who && ((S.check && S.check.roles) || []).find((r) => plain(r.name) === plain(who));
    if (role && !x.voice && value) { S.set.cast[role.name] = value; changed(); drawRows(true); return; }     // roli bor: hamma gaplari shu ovozda
    x.voice = value;
  } else if (key === "tone" || key === "gain") x[key] = value;
  else if (key === "pace") {
    x.pace = x.rate = "";
    if (value === "tez" || value === "sekin") { if (local()) x.pace = value; else x.rate = value === "tez" ? "1.2" : "0.85"; }
    else x.rate = value;
  }
  lines[i] = writeLine(x);
  putLines(lines, key === "voice");
}
function rowDo(card, what) {
  const lines = text().split("\n"), i = Number(card.dataset.line);
  const near = (step) => { let j = i + step; while (j >= 0 && j < lines.length && !lines[j].trim()) j += step; return j >= 0 && j < lines.length ? j : -1; };
  if (what === "hear") { hearRow(card); return; }
  quiet();                                                     // qatorlar oʻrni oʻzgaradi
  if (what === "up" || what === "down") {
    const j = near(what === "up" ? -1 : 1);
    if (j < 0) return;
    [lines[i], lines[j]] = [lines[j], lines[i]];
    putLines(lines, true);
    const b = $(`#rows [data-line="${j}"] [data-do="${what}"]`);
    if (b) b.focus({ preventScroll: true });
    b.closest("li").scrollIntoView({ block: "nearest" });
    return;
  }
  if (what === "add") {
    const x = readLine(lines[i] || "");
    lines.splice(i + 1, 0, `${writeLine({ ...x, body: "" })}`.trimEnd() || " ");
    putLines(lines, true);
    const next = $(`#rows [data-line="${i + 1}"] textarea`) || $("#rows li:last-child textarea");
    if (next) next.focus();
    return;
  }
  if (what === "del") {
    const before = text();
    lines.splice(i, 1);
    putLines(lines, true);
    toast("Qator oʻchirildi.", "info", 6000, { label: "Qaytarish", run: () => { $("#text").value = before; onText(); drawRows(true); } });
  }
}

/* Bitta qatorni sinab eshitish: tarixga yozilmaydi, keyin butun matn tayyorlanganda shu oʻqish ishlatiladi. */
function rowFace(i, face) {
  const b = $(`#rows [data-line="${i}"] [data-do="hear"]`);
  if (!b) return;
  $("use", b).setAttribute("href", face === "play" ? "#i-play" : "#i-stop");
  $("span", b).textContent = face === "wait" ? "Oʻqilyapti…" : face === "on" ? "Toʻxtatish" : "Eshitish";
  b.classList.toggle("busy", face === "wait");
}
function setPlaying(i) {
  if (R.playing >= 0 && R.playing !== i) rowFace(R.playing, "play");
  R.playing = i;
  if (i >= 0) rowFace(i, "on");
}
function quiet() {
  stopDraft();
  if (R.playing >= 0) { $("#preview").pause(); $("#audio").pause(); setPlaying(-1); }
}
async function stopDraft() {
  const d = R.draft;
  R.draft = null;
  if (!d) return;
  rowFace(d.line, "play");
  if (d.id && d.state !== "done") api(`/api/jobs/${d.id}`, { method: "DELETE" }).catch(() => {});
}
async function hearRow(card) {
  const i = Number(card.dataset.line), line = text().split("\n")[i] || "";
  if ((R.draft && R.draft.line === i) || R.playing === i) { quiet(); return; }
  stopDraft();
  if (!readLine(line).body.trim()) { toast("Avval shu qatorga matn yozing."); return; }
  if (S.result && !S.result.demo && sameAs(S.result)) {            // tayyor audioda bor: qayta oʻqilmaydi
    const mine = S.result.lines.filter((l) => l.line === i);
    if (mine.length) { $("#preview").pause(); seek(mine[0].start, true); S.stopAt = mine[mine.length - 1].end + 0.15; setPlaying(i); return; }
  }
  const cast = {};
  for (const r of (S.check && S.check.roles) || []) cast[r.name] = r.voice;
  const d = R.draft = { line: i, state: "wait" };
  rowFace(i, "wait");
  try {
    let job = await api("/api/jobs", { json: { ...request(), text: line, seconds: null, music_id: null, ambience: null, speakers: { ...cast, ...request().speakers }, dialog: speakerOf(readLine(line)) && S.set.dialog ? true : null,
      draft: true, base: baseId() } });
    d.id = job.id;
    while (R.draft === d && !["done", "error", "stopped"].includes(job.state)) {
      await new Promise((go) => setTimeout(go, 350));
      job = await api(`/api/jobs/${job.id}`);
    }
    if (R.draft !== d) return;
    d.state = job.state;
    R.draft = null;
    rowFace(i, "play");
    if (job.state !== "done" || !job.result) { toast(job.error ? job.error.text : "Bu qator oʻqilmadi. Qayta bosing.", "error"); return; }
    S.partial = job.result.id;
    hear(job.result.audio, true);
    setPlaying(i);
  } catch (e) {
    if (R.draft === d) { R.draft = null; rowFace(i, "play"); toast(e.message, "error"); }
  }
}

function showView(view) {
  S.view = view;
  store("korinish", view);
  const rows = view === "qator";
  $("#rows").hidden = !rows;
  $(".sheet-of-paper").hidden = rows;
  $("#open-rows").setAttribute("aria-pressed", String(rows));
  $("#open-rows span").textContent = rows ? "Matn" : "Qatorlar";
  $("#tools").hidden = rows;
  if (rows) { closeTray(); drawRows(true); } else { quiet(); grow(); drawMarks(); }
}

/* ====================================================================== loyihalar */
/* Oʻz kompyuterida va parolli serverda loyiha dasturning oʻzida turadi, umumiy saytda esa shu brauzerda: matn serverda saqlanmaydi. */
const SHELF = "ovoz.loyihalar", SHELF_MAX = 200;
const shared = () => STATUS.personal || STATUS.auth;
const shelfRows = () => { try { const r = JSON.parse(localStorage.getItem(SHELF) || "[]"); return Array.isArray(r) ? r.filter((x) => x && x.id && x.name && x.data) : []; } catch (e) { return []; } };
const shelfKeep = (rows) => { try { localStorage.setItem(SHELF, JSON.stringify(rows)); } catch (e) { throw new Error("Brauzerda joy qolmadi. Keraksiz loyihani oʻchirib, qayta saqlang."); } };
const shelf = {
  async list() {
    if (shared()) return (await api("/api/projects")).items;
    return shelfRows().map(({ data, ...p }) => p).sort((a, b) => b.saved - a.saved);
  },
  async save(id, name, data) {
    if (shared()) return api("/api/projects", { json: { id, name, data } });
    const rows = shelfRows().filter((x) => x.id !== id);
    if (rows.length >= SHELF_MAX) throw new Error(`Loyihalar soni ${SHELF_MAX} taga yetdi. Keraksizini oʻchiring.`);
    const row = { id: id || Array.from(crypto.getRandomValues(new Uint8Array(16)), (n) => n.toString(16).padStart(2, "0")).join(""), name, saved: Date.now() / 1000, engine: data.engine, chars: data.text.length, data };
    shelfKeep([row, ...rows]);
    return row;
  },
  async open(id) {
    if (shared()) return api(`/api/projects/${id}`);
    const row = shelfRows().find((x) => x.id === id);
    if (!row) throw new Error("Bu loyiha topilmadi.");
    return row;
  },
  async drop(id) {
    if (shared()) return api(`/api/projects/${id}`, { method: "DELETE" });
    shelfKeep(shelfRows().filter((x) => x.id !== id));
  },
};
function askName(title, value) {
  const box = $("#ask"), input = $("#ask-name");
  $("#ask-title").textContent = title;
  input.value = value;
  box.returnValue = "";
  box.showModal();
  input.select();
  return new Promise((done) => box.addEventListener("close", () => done(box.returnValue === "ha" ? input.value.trim() : ""), { once: true }));
}
async function saveProject() {
  const t = text();
  if (!t.trim()) return;
  const opened = S.project;
  const name = opened ? opened.name : await askName("Loyiha nomi", headline(t).slice(0, 60));
  if (!name) return;
  try {
    const got = await shelf.save(opened ? opened.id : null, name, { v: 1, engine: engine(), text: t, set: S.set, result: S.result && !S.result.demo ? S.result.id : null });
    S.project = { id: got.id, name: got.name };
    await loadProjects();
    toast(shared() ? `«${got.name}» saqlandi.` : `«${got.name}» shu brauzerda saqlandi.`, "info", 4200, opened ? { label: "Nusxa qilib saqlash", run: () => { S.project = null; saveProject(); } } : null);
  } catch (e) { toast(e.message, "error"); }
}
const askProjects = newest(() => shelf.list());
async function loadProjects() {
  try { S.projects = await askProjects() || S.projects; } catch (e) { S.projects = S.projects || []; }
  drawShelf();
}
/* «Audiolarim» va «Loyihalar» bitta joyda, ikki yorliq boʻlib turadi */
function drawShelf() {
  const audios = S.mine ? S.mine.items.length : 0, projects = (S.projects || []).length;
  if (S.shelf === "loyiha" ? !projects : !audios) S.shelf = projects && !audios ? "loyiha" : audios ? "audio" : S.shelf;
  $("#mine").hidden = $("#mine-link").hidden = !audios && !projects;
  const loyiha = S.shelf === "loyiha";
  $("#shelf-audio").setAttribute("aria-pressed", String(!loyiha));
  $("#shelf-project").setAttribute("aria-pressed", String(loyiha));
  $("#shelf-audio").textContent = `Audiolarim${audios ? ` (${audios})` : ""}`;
  $("#shelf-project").textContent = `Loyihalar${projects ? ` (${projects})` : ""}`;
  $("#mine-list").hidden = loyiha || !audios;
  $("#project-list").hidden = !loyiha || !projects;
  const words = wordsOf(S.findMine), fit = (S.projects || []).filter((p) => words.every((w) => plain(p.name).includes(w)));
  $("#project-list").innerHTML = !fit.length ? `<li class="none">Bunday loyiha topilmadi.</li>` : fit.map((p) => `<li><div class="take ${S.project && S.project.id === p.id ? "now" : ""}">
      <button type="button" class="open" data-project="${p.id}"><b translate="no">${esc(p.name)}</b><small>${p.engine === "gapiring" ? "Gapiring" : "Google"}, ${fmtNum(p.chars)} belgi, ${day(p.saved)}</small></button>
      <button type="button" class="icon" data-drop-project="${p.id}" aria-label="${esc(p.name)}: oʻchirish">${icon("trash")}</button></div></li>`).join("");
}
async function openProject(id) {
  try {
    const p = await shelf.open(id), d = p.data || {}, was = snapshot(), away = await joinSystem(d.engine);
    const set = {};
    for (const key of Object.keys(DEFAULTS)) if (d.set && typeof d.set[key] === typeof DEFAULTS[key] && !["engine", "per"].includes(key)) set[key] = d.set[key];
    if (d.set && d.set.talaffuz === undefined) set.talaffuz = "";     // talaffuz tanlovi yoʻq paytda saqlangan: audiosi eskicha qoladi
    if (d.set && d.set.music && d.set.music.id) set.music = d.set.music;
    const gone = dropLost(set);
    if (!set.voice) delete set.voice;
    if (set.tone && !S.tones.some((t) => t.key === set.tone)) delete set.tone;
    replaceText(String(d.text || ""), { ...structuredCloneSafe(DEFAULTS), engine: engine(), per: S.set.per, voice: S.set.voice, ...set }, `«${p.name}» ochildi.${away || gone}`, was);
    S.project = { id: p.id, name: p.name };
    drawEverything(); drawShelf();
    if (d.result && !S.job) { try { showResult(await api(`/api/history/${d.result}`)); } catch (e) { /* audiosi oʻchirilgan: matni va sozlamalari ochildi */ } }
    window.scrollTo({ top: 0, behavior: calmMotion.matches ? "auto" : "smooth" });
  } catch (e) { toast(e.message, "error"); loadProjects(); }
}
async function dropProject(id) {
  const p = S.projects.find((x) => x.id === id);
  if (!window.confirm(Til.say(`«${p.name}» loyihasi oʻchirilsinmi? Undan tayyorlangan audiolar qoladi.`))) return;
  try { await shelf.drop(id); toast("Loyiha oʻchirildi."); } catch (e) { toast(e.message, "error"); }
  if (S.project && S.project.id === id) S.project = null;
  loadProjects();
}

/* ====================================================================== model fayllari (faqat shu kompyuterdagi tizim uchun) */
const models = () => (STATUS && local() && system().models) || [];
const modelChosen = () => models().find((m) => m.key === (S.set.model || system().default_model));
/* Alohida modelda turadigan ovoz (Saida) tanlangan-u, fayli hali yoʻq boʻlsa, avval oʻsha kerak */
const modelNow = () => models().find((m) => m.voice && m.state !== "ready" && (m.voice === S.set.voice || ((S.check && S.check.needs) || []).includes(m.key))) || modelChosen();
function drawModels() {
  const list = models().filter((m) => !m.tool || STATUS.personal), box = $("#models");
  $("#models-set").hidden = !list.length || (!STATUS.personal && list.filter((m) => !m.voice && !m.tool).length < 2);      // mehmon faqat tanlaydi
  const at = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.model || document.activeElement.value : "";
  box.innerHTML = list.map((m) => {
    const on = m === modelChosen(), pct = Math.round(m.progress * 100);
    const act = !STATUS.personal ? "" : m.state === "ready" ? (m.key === system().default_model ? "" : `<button type="button" class="link" data-model-drop="${m.key}">Faylini oʻchirish</button>`)
      : m.state === "loading" ? `<button type="button" class="link" data-model-drop="${m.key}">Toʻxtatish</button>`
      : `<button type="button" class="link" data-model="${m.key}">Yuklab olish, ${fmtNum(m.mb)} MB</button>`;
    const about = `<span><b>${esc(m.label)}</b><small>${esc(m.note)}. ${fmtNum(m.mb)} MB, ishlaganda ${fmtNum(m.memory)} MB xotira.</small></span>`;
    return `<div class="model ${on ? "on" : ""}">${m.voice || m.tool ? about : `<label><input type="radio" name="model" value="${m.key}" ${on ? "checked" : ""}>${about}</label>`}
      ${m.state === "loading" ? `<progress max="100" value="${pct}">${pct}%</progress>` : ""}${m.state === "error" ? `<p class="warn">${esc(m.error)}</p>` : ""}${act}</div>`;
  }).join("");
  if (at) { const again = $$("button, input", box).find((b) => b.dataset.model === at || b.value === at); if (again) again.focus({ preventScroll: true }); }
  drawModelCard();
}
/* Quloq (gaplarni eshitib tekshiradigan model) oʻz kompyuterida, tayyor audioning gaplari ostida bir marta taklif qilinadi; matnda summa boʻlsa, yana bir marta */
const SUM = /\d{1,3}(?:[\s.,]\d{3})+(?!\d)|\d{5,}|(?:^|\P{L})(?:ming|million|milliard)/iu;
const hasSum = () => Boolean(S.result && !S.result.demo && SUM.test(S.result.request.text));
function drawEar() {
  const m = models().find((x) => x.tool), box = $("#ear-offer"), sum = hasSum(), later = store("quloq");
  box.hidden = !m || !STATUS.personal || m.state === "ready" || !S.result || Boolean(S.result.demo) || (m.state === "absent" && Boolean(later) && (!sum || later === "summa"));
  if (box.hidden) return;
  const pct = Math.round(m.progress * 100), get = (name) => `<button type="button" class="btn" data-model="${m.key}">${name}</button><button type="button" class="btn secondary" data-ear-later>Keyin</button>`;
  const html = m.state === "loading" ? `<p><b>Quloq yuklab olinyapti: ${pct}%</b> Tugagach, har bir gap eshitib tekshiriladi.</p><progress max="100" value="${pct}">${pct}%</progress>`
    : m.state === "error" ? `<p><b>Quloq yuklanmadi.</b> ${esc(m.error)}</p>${get("Qayta urinish")}`
    : `<p><b>${sum ? "Matnda summa yoki muhim son bor." : "Xato soʻzlarni sayt oʻzi topsinmi?"}</b> ${sum ? "Model ularni ham baʼzan adashtiradi. " : ""}«Quloq» har bir gapni eshitib tekshiradi: soʻz buzilsa yoki son boshqacha chiqsa, qayta oʻqitadi. Bir marta yuklanadi, ${fmtNum(m.mb)} MB.</p>${get("Yuklab olish")}`;
  if (box.innerHTML !== html) box.innerHTML = html;
}
/* Model hali yuklanmagan boʻlsa, sahifaning eng yuqorisida aytiladi */
function drawModelCard() {
  const m = modelNow(), box = $("#model-card");
  box.hidden = !m || m.state === "ready";
  if (!box.hidden) {
    const pct = Math.round(m.progress * 100);
    const said = !STATUS.personal ? `<p><b>${m.voice ? "Saida ovozi" : "Gapiring"} hali tayyor emas.</b> ${m.state === "loading" ? "Server uni yuklab olyapti, birozdan keyin ochiladi." : "Hozircha boshqa ovozni tanlang."}</p>` : m.state === "loading" ? `<p><b>${m.voice ? "Saida ovozi" : "Gapiring modeli"} yuklab olinyapti: ${pct}%</b> Bu bir marta, ${fmtNum(m.mb)} MB. Keyin internetsiz ham ishlaydi, matningiz kompyuterdan chiqmaydi.</p>`
      : m.state === "error" ? `<p><b>Model yuklanmadi.</b> ${esc(m.error)}</p>` : `<p><b>${m.voice ? "Saida ovozini" : "Gapiring modelini"} bir marta yuklab olish kerak: ${fmtNum(m.mb)} MB.</b> Keyin internetsiz, bepul va cheksiz ishlaydi.</p>`;
    const html = `${said}${m.state === "loading" ? `<progress max="100" value="${pct}">${pct}%</progress>` : STATUS.personal ? `<button type="button" class="btn" data-model="${m.key}">${m.state === "error" ? "Qayta urinish" : "Yuklab olish"}</button>` : ""}`;
    if (box.innerHTML !== html) box.innerHTML = html;
  }
  drawEar();
  if (models().some((x) => x.state === "loading")) watchModels();
}
let modelTimer = 0;
function watchModels() {
  clearTimeout(modelTimer);
  modelTimer = setTimeout(async () => {
    try {
      const got = await api("/api/models"), mine = STATUS.engines.find((e) => e.local), was = models().filter((m) => m.state === "loading").map((m) => m.key);
      mine.models = got.models;
      const ready = models().filter((m) => m.state === "ready" && was.includes(m.key));
      for (const m of ready) for (const v of S.voices) if (v.id === m.voice) v.here = true;
      if (ready.length) { if (S.check) S.check.needs = []; drawVoices(); check(); }
      drawModels();
      if (ready.length) toast(!STATUS.personal ? "Ovoz tayyor." : ready[0].tool ? "Quloq tayyor. Endi har bir gap eshitib tekshiriladi." : ready[0].voice ? "Saida ovozi tayyor. Endi internetsiz ham ishlaydi." : "Gapiring modeli tayyor. Endi internetsiz ham ishlaydi.", "info", 6000);
    } catch (e) { watchModels(); }
  }, 1000);
}
async function modelDo(name, method) {
  try {
    await api(`/api/models/${name}`, { method });
    if (method === "POST") fault("");
    const mine = STATUS.engines.find((e) => e.local);
    mine.models = (await api("/api/models")).models;
    for (const v of S.voices) { const m = models().find((x) => x.voice === v.id); if (m) v.here = m.state === "ready"; }
    drawVoices();
    drawModels();
  } catch (e) { toast(e.message, "error", 7000); }
}

/* ====================================================================== shu kompyuter: telefon, kalitlar, toʻxtatish */
/* Faqat dastur oʻrnatilgan kompyuterning oʻzida (localhost) koʻrinadi: server ham telefondan kelgan bunday soʻrovni bajarmaydi */
const atHome = () => Boolean(STATUS && STATUS.personal) && ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
function drawHome() { $("#home-set").hidden = !atHome(); }

function drawPhone(st) {
  const box = $("#phone-box"), button = (what, label) => `<button type="button" class="btn${what === "off" || what === "copy" ? " secondary" : ""}" data-phone="${what}">${label}</button>`;
  const why = "Telefoningizda shu saytning oʻzi ochiladi, ovozni esa shu kompyuter tayyorlaydi.";
  if (!st) { box.innerHTML = "<p>Tekshirilyapti…</p>"; return; }
  box.innerHTML = {
    xato: () => `<p>${esc(st.text)}</p><div class="fold-do">${button("look", "Qayta tekshirish")}</div>`,
    ornatish: () => `<p>${why} Ikkalasini bepul Tailscale dasturi bogʻlaydi: internetga port ochilmaydi, faqat sizning qurilmalaringiz kiradi.</p>
      <ol><li>Kompyuterga va telefonga <a href="https://tailscale.com/download" target="_blank" rel="noopener">Tailscale</a> oʻrnating.</li><li>Ikkalasida bitta akkaunt bilan kiring.</li><li>Shu yerga qaytib, tugmani bosing.</li></ol>
      <div class="fold-do">${button("look", "Oʻrnatdim, tekshirish")}</div><p class="hint">Tailscale shaxsiy foydalanish uchun bepul.</p>`,
    kirish: () => `<p>Tailscale bu kompyuterda ishlamayapti. Dasturni oching va akkauntingizga kiring: telefonda ham shu akkaunt boʻlsin.</p><div class="fold-do">${button("look", "Qayta tekshirish")}</div>`,
    tayyor: () => `<p>${why} Tailscale tayyor: faqat sizning akkauntingizdagi qurilmalar kira oladi.</p><div class="fold-do">${button("on", "Yoqish")}</div>`,
    ruxsat: () => `<p>Tailscale bir marta ruxsat soʻrayapti. Sahifani ochib, «Enable» tugmasini bosing, keyin shu yerda «Yoqish»ni yana bosing.</p>
      <div class="fold-do"><a class="btn secondary" href="${esc(st.url)}" target="_blank" rel="noopener">Ruxsat sahifasi</a>${button("on", "Yoqish")}</div>`,
    yoqilgan: () => `<p>Telefon kamerasini kodga qarating yoki manzilni yozing. Telefonda Tailscale yoqilgan boʻlsin, kompyuter esa uxlab qolmasin.</p>
      ${st.qr ? `<img src="${esc(st.qr)}" width="208" height="208" alt="Telefon uchun QR kod">` : ""}<p class="address" translate="no">${esc(st.url)}</p>
      <div class="fold-do">${button("copy", "Manzilni nusxalash")}${button("off", "Oʻchirish")}</div><p class="hint">Telefonda sahifani «Bosh ekranga qoʻshish» orqali ilova qilib qoʻysa boʻladi.</p>`,
  }[st.step]();
  box.dataset.url = st.url || "";
}
async function phoneDo(what) {
  if (what === "copy") {
    const url = $("#phone-box").dataset.url;
    try { await navigator.clipboard.writeText(url); toast("Manzil nusxalandi."); } catch (e) { window.prompt(Til.say("Manzilni nusxalang:"), url); }
    return;
  }
  if (what === "look") drawPhone(null);
  else for (const b of $$("#phone-box button")) b.disabled = true;
  try { drawPhone(await (what === "look" ? api("/api/phone") : api("/api/phone", { json: { on: what === "on" } }))); }
  catch (e) { drawPhone({ step: "xato", text: e.message }); }
  const next = $("#phone-box .btn");
  if (next) next.focus({ preventScroll: true });
}

function drawKeys(st) {
  $("#keys-now").textContent = st.count ? `Qoʻyilgan kalitlar: ${st.count} ta (${st.ends.map((x) => `…${x}`).join(", ")}). Yangisi yozilsa, eskilari oʻrnini oladi.`
    : "Kalit qoʻyilmagan. U faqat Google ovozlari uchun kerak: Gapiring va Saida kalitsiz ishlaydi.";
  $("#keys-drop").hidden = !st.count;
}
async function saveKeys(keys) {
  try {
    const st = await api("/api/keys", { json: { keys } });
    $("#keys").value = "";
    drawKeys(st);
    await loadStatus();
    drawSystems();
    toast(st.count ? "Kalit saqlandi. Google ovozlari ochiq." : "Kalitlar oʻchirildi.");
  } catch (e) { toast(e.message, "error", 7000); }
}
async function stopApp() {
  if (!window.confirm(Til.say("Dastur toʻxtatilsinmi? Tayyorlanayotgan ovoz ham toʻxtaydi."))) return;
  try { await api("/api/stop", { method: "POST" }); } catch (e) { toast(e.message, "error", 7000); return; }
  S.ready = false;
  if ($("#sheet").open) $("#sheet").close();
  $("#offline p").textContent = "Dastur toʻxtatildi. Qayta ochish uchun ish stolidagi «Oʻzbek Ovoz» belgisini bosing.";
  $("#offline").hidden = false;
  $("#offline").scrollIntoView({ block: "center" });
}
function setupHome() {
  $("#phone-set").addEventListener("toggle", (e) => { if (e.target.open) phoneDo("look"); });
  $("#phone-box").addEventListener("click", (e) => { const b = e.target.closest("[data-phone]"); if (b) phoneDo(b.dataset.phone); });
  $("#keys-set").addEventListener("toggle", async (e) => { if (e.target.open) try { drawKeys(await api("/api/keys")); } catch (err) { toast(err.message, "error"); } });
  $("#keys-save").addEventListener("click", () => { const keys = $("#keys").value.trim(); if (keys) saveKeys(keys); else $("#keys").focus(); });
  $("#keys-drop").addEventListener("click", () => { if (window.confirm(Til.say("Hamma Google kalitlari oʻchirilsinmi?"))) saveKeys(""); });
  $("#stop-app").addEventListener("click", stopApp);
}

/* Model muallifi: litsenziya talab qiladi, ovozlar roʻyxati tagida va sahifa oxirida turadi */
function drawCredit() {
  const sys = STATUS && S.set.engine ? system() : null, html = sys && sys.local
    ? `Ovoz modeli: <a href="https://huggingface.co/islomov/gapi-uz-gapiring-v2" target="_blank" rel="noopener">Gapiring by Gapi</a>, an adaptation of <a href="https://huggingface.co/kyutai/pocket-tts" target="_blank" rel="noopener">Kyutai Pocket TTS</a>, <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a>. Saida: <a href="https://github.com/snakers4/silero-models" target="_blank" rel="noopener">Silero</a>, MIT.${models().some((m) => m.tool) ? ` Quloq: <a href="https://huggingface.co/uzinfocom-edu-ai/asr-uz-fastconformer-large" target="_blank" rel="noopener">uzinfocom-edu-ai FastConformer</a>, Apache-2.0.` : ""}`
    : sys ? `Ovozlar: Google Gemini TTS. <a href="https://ai.google.dev/gemini-api/terms" target="_blank" rel="noopener">Foydalanish shartlari</a>.` : "";
  $$("[data-credit]").forEach((p) => { if (p.innerHTML !== html) p.innerHTML = html; });
}

/* ====================================================================== */
function setupWorkshop() {
  setupHome();
  document.addEventListener("til", () => drawRows());
  const rows = $("#rows");
  rows.addEventListener("input", (e) => { if (e.target.dataset.k === "body") { fitRow(e.target); rowChanged(e.target.closest("li"), "body", e.target.value); } });
  rows.addEventListener("change", (e) => { if (e.target.tagName === "SELECT") rowChanged(e.target.closest("li"), e.target.dataset.k, e.target.value); });
  rows.addEventListener("click", (e) => { const b = e.target.closest("[data-do]"); if (b) rowDo(b.closest("li"), b.dataset.do); });
  $("#row-add").addEventListener("click", () => {
    const t = text().replace(/\s+$/, "");
    putLines([...(t ? t.split("\n") : []), " "], true);
    const last = $("#rows li:last-child textarea");
    if (last) last.focus();
  });
  for (const id of ["#preview", "#audio"]) for (const name of ["pause", "ended"]) $(id).addEventListener(name, () => { if ($("#preview").paused && $("#audio").paused) setPlaying(-1); });
  $("#open-rows").addEventListener("click", () => showView(S.view === "qator" ? "matn" : "qator"));
  $("#save-project").addEventListener("click", saveProject);
  $("#shelf-audio").addEventListener("click", () => { S.shelf = "audio"; drawMine(); });
  $("#shelf-project").addEventListener("click", () => { S.shelf = "loyiha"; drawMine(); });
  $("#project-list").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.project) openProject(b.dataset.project);
    if (b.dataset.dropProject) dropProject(b.dataset.dropProject);
  });
  $("#models").addEventListener("change", (e) => {
    if (e.target.name !== "model") return;
    const m = models().find((x) => x.key === e.target.value);
    S.set.model = m.key === system().default_model ? "" : m.key;
    changed(); drawVoices();
    if (STATUS.personal && (m.state === "absent" || m.state === "error")) toast(`Bu modelni bir marta yuklab olish kerak: ${fmtNum(m.mb)} MB.`, "info", 7000, { label: "Yuklab olish", run: () => modelDo(m.key, "POST") });
  });
  for (const id of ["#models", "#model-card", "#ear-offer"]) $(id).addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (b && b.dataset.model) modelDo(b.dataset.model, "POST");
    if (b && b.dataset.modelDrop) modelDo(b.dataset.modelDrop, "DELETE");
    if (b && b.dataset.earLater !== undefined) { store("quloq", hasSum() ? "summa" : "keyin"); drawEar(); toast("Keyin ham yuklab olsa boʻladi: Sozlamalar, «Ovoz modellari».", "info", 5000); }
  });
  const ask = $("#ask");
  $("form", ask).addEventListener("submit", (e) => { e.preventDefault(); if ($("#ask-name").value.trim()) ask.close("ha"); });
  $("#ask-no").addEventListener("click", () => ask.close(""));
  if (store("korinish") === "qator") showView("qator");
}

startPage();
