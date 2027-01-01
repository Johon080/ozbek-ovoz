/* Umumiy yordamchilar: so'rovlar, xabarlar, holat. */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function errorText(data, status) {
  if (data && data.detail) {
    if (typeof data.detail === "string") return data.detail;
    if (Array.isArray(data.detail)) return data.detail.map((d) => `${(d.loc || []).slice(-1)[0] || ""}: ${d.msg}`).join("; ");
    return JSON.stringify(data.detail);
  }
  if (status === 502 || status === 503 || status === 504) return "Server hozir yangilanyapti. Yarim daqiqadan keyin qayta urinib koʻring.";
  return `Serverda xato yuz berdi (${status}). Qayta urinib koʻring.`;
}

async function api(path, opts = {}) {
  const init = { ...opts, headers: { ...(opts.headers || {}) } };
  if (opts.json !== undefined) {
    init.body = JSON.stringify(opts.json);
    init.headers["Content-Type"] = "application/json";
    init.method = opts.method || "POST";
    delete init.json;
  }
  let res;
  try {
    res = await fetch(path, init);
  } catch (e) {
    if (e.name === "AbortError") throw e;
    throw Object.assign(new Error("Internetga ulanib boʻlmadi. Ulanishni tekshirib, qayta urinib koʻring."), { code: "offline" });
  }
  const type = res.headers.get("content-type") || "";
  const data = type.includes("application/json") ? await res.json().catch(() => null) : await res.text();
  if (!res.ok) {
    throw Object.assign(new Error(errorText(data, res.status)), { status: res.status, code: (data && data.code) || "", until: (data && data.until) || null });
  }
  return data;
}

let toastTimer = null;
/* action: {label, run} - xabar ichidagi bitta tugma, masalan «Qaytarish». */
function toast(message, kind = "info", ms = 4200, action = null) {
  const el = $("#toast");
  if (!el) return;
  ($("dialog[open]") || document.body).append(el);
  el.replaceChildren(Object.assign(document.createElement("span"), { textContent: message }));
  if (action) {
    const b = Object.assign(document.createElement("button"), { type: "button", textContent: action.label });
    b.addEventListener("click", () => { el.classList.remove("show"); action.run(); });
    el.append(b);
  }
  el.className = `toast show ${kind === "error" ? "error" : ""}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), Math.max(ms, action ? 9000 : 0, message.length * 70));
}

function store(key, value) {
  try {
    if (value === undefined) return localStorage.getItem(`ovoz.${key}`);
    localStorage.setItem(`ovoz.${key}`, value);
  } catch (e) { /* xotira yopiq bo'lsa ham sahifa ishlayveradi */ }
  return null;
}

async function busy(button, fn) {
  const label = button.innerHTML;
  button.disabled = true;
  if (button.dataset.busy) button.textContent = button.dataset.busy;
  try {
    return await fn();
  } finally {
    button.disabled = false;
    button.innerHTML = label;
  }
}

let STATUS = null;
async function loadStatus() {
  STATUS = await api("/api/status");
  markNav(document.body.dataset.page || "studio");
  return STATUS;
}

/* Menyuda faqat haqiqatan ishlaydigan boʻlimlar koʻrinadi. */
function markNav(page) {
  const nav = $(".nav");
  if (!nav) return;
  const on = (STATUS && STATUS.features) || {};
  let shown = 0;
  $$("a", nav).forEach((a) => {
    const key = a.dataset.page;
    a.hidden = !(key === "studio" || key === page || on[key]);
    if (!a.hidden) shown += 1;
    if (key === page) a.setAttribute("aria-current", "page");
  });
  nav.hidden = shown < 2;
}

/* Sozlanmagan boʻlim: ishlamaydigan formalar oʻrniga nima yetishmayotgani aytiladi. */
function showLocked(title, text, needs = [], retry = null) {
  const box = $("#locked");
  $("h1", box).textContent = title;
  $("p", box).textContent = text;
  $("ul", box).innerHTML = needs.map((n) => `<li>${esc(n)}</li>`).join("");
  $("ul", box).hidden = !needs.length;
  const old = $("button", box);
  if (old) old.remove();
  if (retry) {
    const b = Object.assign(document.createElement("button"), { type: "button", className: "btn secondary", textContent: "Qayta urinish" });
    b.addEventListener("click", () => { box.hidden = true; retry(); });
    box.append(b);
  }
  box.hidden = false;
}

/* Tutuq belgilari bir xil koʻrinsin: oʻ, gʻ uchun ʻ, qolganiga ʼ. */
function uzText(text) {
  return String(text ?? "").replace(/([oOgG])['’‘`]/g, "$1ʻ").replace(/['’‘`]/g, "ʼ");
}

function engineOptions(select, { selected, includeDefault = false } = {}) {
  const opts = STATUS.engines.map((e) =>
    `<option value="${e.name}" ${e.available ? "" : "disabled"} ${e.name === selected ? "selected" : ""}>${esc(e.label)}${e.available ? "" : " (kalit kerak)"}</option>`);
  // Bitta xizmat yoqilgan boʻlsa (odatda shunday), tanlaydigan narsa yoʻq: faqat ovozlar roʻyxati qoladi.
  select.hidden = opts.length === 1;
  if (includeDefault && opts.length > 1) opts.unshift(`<option value="">Odatdagi xizmat</option>`);
  select.innerHTML = opts.join("");
}

async function voiceOptions(select, engine, selected) {
  if (!engine) { select.innerHTML = `<option value="">Odatdagi ovoz</option>`; return []; }
  const data = await api(`/api/voices?engine=${encodeURIComponent(engine)}`);
  const usual = (engine === STATUS.call_tts.engine && STATUS.call_tts.voice) || data.default;
  const lost = (id) => ((data.missing || {})[id] ? [{ id, name: data.missing[id], note: "hozir ishlamayapti" }] : []);      // tanlangani jimgina boshqasiga almashmasin
  const name = [...data.voices.filter((v) => v.id === usual), ...lost(usual).map((v) => ({ name: `${v.name}, ${v.note}` })), { name: usual }][0].name;
  const enough = [...lost(selected), ...data.voices.filter((v) => (!v.own_limit && !v.hidden) || v.id === selected)];      // kunlik limiti kichik ovoz bitta qoʻngʻiroqqa ham yetmaydi
  select.innerHTML = `<option value="">Odatdagi ovoz (${esc(name)})</option>` + voiceOptionsHtml(enough, selected);
  return data.voices;
}

// Ovozlar roʻyxati: guruhlarga boʻlingan (Ayol, Erkak, Personajlar), har birida tavsif va ton (yoʻgʻon/ingichka).
function voiceOptionsHtml(voices, selected) {
  const option = (v) => {
    const extra = (v.group ? [v.note, v.tone] : [v.gender, v.note]).filter(Boolean).join(", ");
    return `<option value="${esc(v.id)}" ${v.id === selected ? "selected" : ""}>${esc(v.name)}${extra ? ` (${esc(extra)})` : ""}</option>`;
  };
  const groups = [];
  for (const v of voices) {
    const name = v.group || "";
    let g = groups.find((x) => x.name === name);
    if (!g) groups.push(g = { name, items: [] });
    g.items.push(v);
  }
  return groups.map((g) => g.name
    ? `<optgroup label="${esc(g.name)}">${g.items.map(option).join("")}</optgroup>`
    : g.items.map(option).join("")).join("");
}

const OUTCOMES = {
  promise_to_pay: "Toʻlashga vaʼda berdi", paid_already: "Toʻlaganini aytdi", booked: "Yozildi", confirmed: "Tasdiqladi",
  rescheduled: "Vaqtni koʻchirdi", cancelled: "Bekor qildi", callback: "Qayta qoʻngʻiroq", wrong_person: "Boshqa odam javob berdi",
  refused: "Rad etdi", opted_out: "Qoʻngʻiroq qilmang dedi", transferred: "Operatorga ulandi", no_interest: "Qiziqmadi",
  info_given: "Maʼlumot berildi", other: "Boshqa", no_answer: "Javob bermadi", busy: "Band", failed: "Ulanmadi",
  voicemail: "Avtojavob", no_response: "Gapirmadi", hung_up: "Goʻshakni qoʻydi",
};
const STATUSES = {
  pending: ["Navbatda", ""], retry: ["Qayta uriniladi", "warn"], calling: ["Terilmoqda", "live"], in_progress: ["Suhbatda", "live"],
  completed: ["Tugadi", "ok"], failed: ["Muvaffaqiyatsiz", "bad"], opted_out: ["Qoʻngʻiroq qilinmaydi", "bad"],
  cancelled: ["Bekor qilindi", ""], operator_task: ["Operator uchun", "warn"],
};
const TOOLS = {
  end_call: "Suhbat yakunlandi", record_payment_promise: "Toʻlov vaʼdasi yozildi", get_free_slots: "Boʻsh vaqtlar tekshirildi",
  book_appointment: "Yozib qoʻyildi", schedule_callback: "Qayta qoʻngʻiroq rejalashtirildi", opt_out: "Qoʻngʻiroq qilmaslik roʻyxatiga qoʻshildi",
  transfer_to_human: "Operatorga ulash soʻraldi", confirm_reminder: "Eslatmaga javob yozildi", save_note: "Muhim javob saqlandi",
};

function statusBadge(status) {
  const [label, cls] = STATUSES[status] || [status, ""];
  return `<span class="badge ${cls}">${esc(label)}</span>`;
}

function fmtTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const p = (n) => String(n).padStart(2, "0");
  const year = d.getFullYear() !== new Date().getFullYear() ? `.${d.getFullYear()}` : "";
  return `${p(d.getDate())}.${p(d.getMonth() + 1)}${year} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

function fmtNum(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return String(value ?? "");
  const [int, frac] = String(Math.round(n * 100) / 100).split(".");
  return int.replace(/\B(?=(\d{3})+(?!\d))/g, " ") + (frac ? `,${frac}` : "");
}

function fmtPhone(phone) {
  const m = String(phone || "").match(/^\+998(\d{2})(\d{3})(\d{2})(\d{2})$/);
  return m ? `+998 ${m[1]} ${m[2]} ${m[3]} ${m[4]}` : String(phone || "");
}

function parseVars(text) {
  const out = {};
  String(text || "").split("\n").forEach((line) => {
    const i = line.indexOf(":");
    if (i > 0) {
      const k = line.slice(0, i).trim();
      const v = line.slice(i + 1).trim();
      if (k && v) out[k] = v;
    }
  });
  return out;
}

/* Mikrofon yozuvi (agent sahifasi va vidjet uchun). */
class VoiceRecorder {
  static supported() {
    return Boolean(window.MediaRecorder && navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
  }

  constructor({ maxSeconds = 30, onStop } = {}) {
    this.maxSeconds = maxSeconds;
    this.onStop = onStop;
    this.rec = null;
  }

  get recording() {
    return Boolean(this.rec && this.rec.state === "recording");
  }

  async start() {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    const types = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"];
    const mime = types.find((t) => MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(t));
    const chunks = [];
    this.rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
    this.rec.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
    this.rec.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      clearTimeout(this.timer);
      const type = this.rec.mimeType || mime || "audio/webm";
      const ext = type.includes("mp4") ? "m4a" : type.includes("ogg") ? "ogg" : "webm";
      if (this.onStop) this.onStop(new Blob(chunks, { type }), ext);
    };
    this.rec.start();
    this.timer = setTimeout(() => this.stop(), this.maxSeconds * 1000);
  }

  stop() {
    if (this.recording) this.rec.stop();
  }
}

function micError(e) {
  if (e && (e.name === "NotAllowedError" || e.name === "SecurityError")) {
    return "Mikrofonga ruxsat berilmadi. Brauzer sozlamalarida ruxsat bering (sayt https orqali ochilgan boʻlishi kerak).";
  }
  if (e && e.name === "NotFoundError") return "Mikrofon topilmadi.";
  return `Mikrofon ishlamadi: ${e && e.message ? e.message : e}`;
}
