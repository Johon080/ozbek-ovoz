/* Ovoz studiyasi: matn muharriri, sozlamalar, abr uslubidagi to'lqin pleyeri, ovoz qo'shish. */
const EXAMPLES = {
  reklama: {
    dialog: false,
    text: `[reklama] Diqqat, diqqat! Faqat shu hafta «Bahor» doʻkonlarida barcha kiyimlarga 30 foiz chegirma!
[pichirlab] Sizga bir sir aytaymi? Birinchi 100 ta xaridorga sovgʻa bor.
[baqirib] Shoshiling, aksiya 20-dekabrgacha!
[oddiy] Manzil: Toshkent, Chilonzor tumani. Telefon: +998 90 123 45 67.`,
  },
  dialog: {
    dialog: true,
    text: `Ali: [xursand] Salom, Malika! Qalaysan?
Malika: [hayron] Ali? Seni koʻrmaganimga ancha boʻldi-ku!
Ali: [kulib] Ha, ishlar koʻp edi. [kulgi] Lekin endi boʻshman.
Malika: [mehribon] Unda bugun choyga kel, maza qilib gaplashamiz.`,
  },
  hikoya: {
    dialog: false,
    text: `[hikoya] Qadim zamonda, togʻlar orasidagi kichik qishloqda bir chol yashagan ekan. [pauza 1s]
[sokin] Har tong u bogʻiga chiqib, daraxtlari bilan gaplasharkan.
[qorqib] Bir kuni yarim tunda eshik taqillabdi...
[pichirlab] Kim bor? deb soʻrabdi chol.`,
  },
  video: {
    dialog: false,
    text: `[jiddiy] Bugungi videoda telefoningiz batareyasini uzoqroq ishlatishning 5 ta oddiy usulini koʻrib chiqamiz.
[xursand] Oxirigacha koʻring: 5-usul koʻpchilikka notanish!`,
  },
};

const SUPPORT_NOTE = {
  full: "Emotsiyalar haqiqiy ovoz bilan beriladi.",
  partial: "Emotsiyalar qisman beriladi (kayfiyat rejimlari).",
  imitation: "Emotsiyalar faqat taqlid qilinadi: tezlik, ohang va baland-pastlik oʻzgaradi.",
  none: "",
};
const SPEAKER_RE = /^\s*(\p{L}[\p{L}\p{N}_ ʻʼ'’\-]{0,23}?)\s*:\s+(.*)$/u;

const st = {
  voices: [],
  speakerChoice: {},
  musicId: null,
  duration: 0,
  cues: [],
  peaks: null,
  base: null,
  raf: 0,
};

/* ------------------------------------------------------------------ muharrir */
function insertTag(tag) {
  const ta = $("#text");
  const { selectionStart: a, selectionEnd: b, value } = ta;
  let insert;
  if (b > a) {
    const chosen = value.slice(a, b);
    insert = `[${tag}] ${chosen.trim()} [oddiy] `;
  } else {
    const before = value.slice(0, a);
    const pad = before && !/\s$/.test(before) ? " " : "";
    insert = `${pad}[${tag}] `;
  }
  ta.setRangeText(insert, a, b, "end");
  ta.focus();
  onTextChange();
}

function buildChips() {
  const em = STATUS.emotions;
  $("#emotion-chips").innerHTML = em.emotions
    .map((e) => `<button type="button" class="chip" data-tag="${esc(e.key)}">${esc(e.label)}</button>`).join("");
  $("#event-chips").innerHTML = em.events
    .map((e) => `<button type="button" class="chip event" data-tag="${esc(e.key)}">${esc(e.label)}</button>`).join("")
    + `<button type="button" class="chip pause" data-tag="pauza 1s">Pauza 1 s</button>`
    + `<button type="button" class="chip pause" data-tag="oddiy">Oddiy ohang</button>`;
  $$(".chip[data-tag]").forEach((chip) => chip.addEventListener("click", () => insertTag(chip.dataset.tag)));
}

let draftTimer = null;
function onTextChange() {
  const n = $("#text").value.length;
  const max = STATUS.max_chars || 5000;
  const el = $("#char-count");
  el.textContent = `${fmtNum(n)} / ${fmtNum(max)} belgi`;
  el.style.color = n > max ? "var(--anor)" : "";
  if ($("#dialog").checked) renderSpeakers();
  clearTimeout(draftTimer);
  draftTimer = setTimeout(() => store("draft", $("#text").value), 400);
}

function detectSpeakers() {
  const names = [];
  $("#text").value.split("\n").forEach((line) => {
    const m = line.match(SPEAKER_RE);
    if (m && !names.includes(m[1].trim()) && names.length < 8) names.push(m[1].trim());
  });
  return names;
}

function renderSpeakers() {
  const box = $("#speakers");
  const names = detectSpeakers();
  box.hidden = !$("#dialog").checked;
  if (!names.length) {
    box.innerHTML = `<p class="tiny muted">Qatorlarni «Ali: Salom!» koʻrinishida yozing, har bir ismga ovoz tanlanadi.</p>`;
    return;
  }
  const voiceOpts = (selected) => `<option value="">Avtomatik</option>` + voiceOptionsHtml(st.voices, selected);
  box.innerHTML = names.map((name, i) => `
    <div class="speaker"><label for="spk-${i}">${esc(name)}</label>
      <select id="spk-${i}" data-speaker="${esc(name)}">${voiceOpts(st.speakerChoice[name] || "")}</select></div>`).join("");
  $$("select[data-speaker]", box).forEach((sel) =>
    sel.addEventListener("change", () => { st.speakerChoice[sel.dataset.speaker] = sel.value; }));
}

/* ------------------------------------------------------------------ sozlamalar */
async function onEngineChange() {
  const engine = $("#engine").value;
  const info = STATUS.engines.find((e) => e.name === engine);
  const support = info && !/emotsiya/i.test(info.description) ? SUPPORT_NOTE[info.emotion_support] || "" : "";
  $("#engine-note").textContent = info ? `${info.description} ${support}`.trim() : "";
  store("engine", engine);
  st.speakerChoice = {};
  try {
    st.voices = await voiceOptions($("#voice"), engine, store("voice." + engine));
  } catch (e) {
    st.voices = [];
    $("#voice").innerHTML = "";
    toast(e.message, "error");
  }
  renderSpeakers();
}

function collectSpeakers() {
  const out = {};
  Object.entries(st.speakerChoice).forEach(([k, v]) => { if (v) out[k] = v; });
  return out;
}

async function uploadMusic(file) {
  const form = new FormData();
  form.append("file", file);
  const data = await api("/api/music", { method: "POST", body: form });
  st.musicId = data.music_id;
  $("#music-name").textContent = data.name || "musiqa";
  $("#music-picked").hidden = false;
  $("#music-volume-field").hidden = false;
  $("#music-file").hidden = true;
}

function removeMusic() {
  st.musicId = null;
  $("#music-picked").hidden = true;
  $("#music-volume-field").hidden = true;
  $("#music-file").hidden = false;
  $("#music-file").value = "";
}

/* ------------------------------------------------------------------ ovozlashtirish */
async function renderVoice() {
  const text = $("#text").value.trim();
  if (!text) {
    toast("Avval matn yozing yoki namuna qoʻying.", "error");
    $("#text").focus();
    return;
  }
  const body = {
    text,
    engine: $("#engine").value,
    voice: $("#voice").value || null,
    speed: Number($("#speed").value),
    pitch: Number($("#pitch").value),
    dialog: $("#dialog").checked,
    speakers: $("#dialog").checked ? collectSpeakers() : {},
    read_numbers: $("#read-numbers").checked,
    music_id: st.musicId,
    music_volume: Number($("#music-volume").value),
    include_base64: false,
  };
  const btn = $("#render");
  await busy(btn, async () => {
    try {
      const data = await api("/api/tts/full", { json: body });
      await showResult(data);
      toast(`Tayyor: ${fmtDur(data.duration)}`);
    } catch (e) {
      toast(e.message, "error", 7000);
    }
  });
}

async function showResult(data) {
  const audio = $("#audio");
  audio.pause();
  audio.src = data.audio_url;
  $("#dl-mp3").href = data.audio_url;
  const srt = $("#dl-srt");
  srt.hidden = !data.srt_url;
  if (data.srt_url) srt.href = data.srt_url;
  $("#read-text").textContent = data.text || "";
  st.cues = parseSrt(data.srt || "");
  st.duration = data.duration || 0;
  $("#caption").textContent = "";
  $("#player").hidden = false;
  st.peaks = await loadPeaks(data.audio_url);
  st.base = null;
  drawWave();
  updateTime();
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  $("#player").scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "nearest" });
}

/* ------------------------------------------------------------------ abr to'lqini */
function parseSrt(srt) {
  const toSec = (s) => {
    const m = s.match(/(\d+):(\d+):(\d+)[,.](\d+)/);
    return m ? Number(m[1]) * 3600 + Number(m[2]) * 60 + Number(m[3]) + Number(m[4]) / 1000 : 0;
  };
  return srt.trim().split(/\r?\n\s*\r?\n/).map((block) => {
    const lines = block.split(/\r?\n/);
    const idx = lines.findIndex((l) => l.includes("-->"));
    if (idx < 0) return null;
    const [a, b] = lines[idx].split("-->");
    return { start: toSec(a), end: toSec(b), text: lines.slice(idx + 1).join(" ").trim() };
  }).filter(Boolean);
}

async function loadPeaks(url) {
  const N = 1600;
  try {
    const buf = await (await fetch(url)).arrayBuffer();
    const Ctx = window.AudioContext || window.webkitAudioContext;
    const ctx = new Ctx();
    const audioBuf = await ctx.decodeAudioData(buf);
    ctx.close();
    const data = audioBuf.getChannelData(0);
    st.duration = audioBuf.duration || st.duration;
    const step = Math.max(1, Math.floor(data.length / N));
    const peaks = new Float32Array(N);
    let max = 0;
    for (let i = 0; i < N; i++) {
      let sum = 0;
      let count = 0;
      const end = Math.min(data.length, (i + 1) * step);
      for (let j = i * step; j < end; j += 2) { sum += data[j] * data[j]; count++; }
      const rms = count ? Math.sqrt(sum / count) : 0;
      peaks[i] = rms;
      if (rms > max) max = rms;
    }
    for (let i = 0; i < N; i++) peaks[i] = max ? Math.pow(peaks[i] / max, 0.75) : 0;
    return peaks;
  } catch (e) {
    // Brauzer audioni ocha olmasa ham, subtitr ranglari bilan tekis to'lqin chiziladi.
    return new Float32Array(N).fill(0.35);
  }
}

function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function rgba(hex, alpha) {
  const h = hex.replace("#", "");
  const n = parseInt(h.length === 3 ? h.split("").map((c) => c + c).join("") : h, 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
}

function bar(i) {
  // Har bir ustun uchun o'zgarmas "tasodifiy" son: abr matosidagi kabi notekis, lekin har safar bir xil.
  const x = Math.sin(i * 12.9898) * 43758.5453;
  return x - Math.floor(x);
}

function cueIndexAt(t) {
  for (let i = 0; i < st.cues.length; i++) {
    if (t >= st.cues[i].start && t < st.cues[i].end) return i;
  }
  return -1;
}

function buildBase(w, h, dpr) {
  const base = document.createElement("canvas");
  base.width = Math.round(w * dpr);
  base.height = Math.round(h * dpr);
  const g = base.getContext("2d");
  g.scale(dpr, dpr);
  const palette = ["--cobalt", "--ishkor", "--anor", "--zafar"].map(cssVar);
  const rest = cssVar("--line-strong");
  const barW = 3;
  const gap = 2;
  const n = Math.max(1, Math.floor((w + gap) / (barW + gap)));
  const mid = h / 2;
  const peaks = st.peaks || new Float32Array(1).fill(0.3);
  for (let i = 0; i < n; i++) {
    const p0 = Math.floor((i / n) * peaks.length);
    const p1 = Math.max(p0 + 1, Math.floor(((i + 1) / n) * peaks.length));
    let amp = 0;
    for (let j = p0; j < p1; j++) amp = Math.max(amp, peaks[j] || 0);
    const t = ((i + 0.5) / n) * st.duration;
    const cue = cueIndexAt(t);
    const color = cue >= 0 ? palette[cue % palette.length] : rest;
    const half = Math.max(2, Math.max(0.05, amp) * (mid - 3));
    const feather = 0.16 + 0.22 * bar(i);
    const grad = g.createLinearGradient(0, mid - half, 0, mid + half);
    grad.addColorStop(0, rgba(color, 0));
    grad.addColorStop(feather / 2, rgba(color, 1));
    grad.addColorStop(1 - feather / 2, rgba(color, 1));
    grad.addColorStop(1, rgba(color, 0));
    g.fillStyle = grad;
    g.fillRect(i * (barW + gap), mid - half, barW, half * 2);
  }
  return base;
}

function drawWave() {
  const canvas = $("#wave");
  if (!canvas || $("#player").hidden) return;
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth;
  const h = canvas.clientHeight;
  if (!w || !h) return;
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    st.base = null;
  }
  if (!st.base) st.base = buildBase(w, h, dpr);
  const g = canvas.getContext("2d");
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.clearRect(0, 0, canvas.width, canvas.height);
  const t = $("#audio").currentTime || 0;
  const played = st.duration ? Math.min(1, t / st.duration) * canvas.width : 0;
  g.globalAlpha = 0.35;
  g.drawImage(st.base, 0, 0);
  if (played > 0) {
    g.save();
    g.beginPath();
    g.rect(0, 0, played, canvas.height);
    g.clip();
    g.globalAlpha = 1;
    g.drawImage(st.base, 0, 0);
    g.restore();
  }
  g.globalAlpha = 1;
  g.fillStyle = cssVar("--ink");
  g.fillRect(Math.max(0, Math.round(played - dpr)), 0, Math.round(2 * dpr), canvas.height);
}

function fmtDur(sec) {
  const s = Math.max(0, Math.round(sec || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function updateTime() {
  const audio = $("#audio");
  const t = audio.currentTime || 0;
  $("#time").textContent = `${fmtDur(t)} / ${fmtDur(st.duration)}`;
  const wave = $("#wave");
  wave.setAttribute("aria-valuemax", String(Math.round(st.duration)));
  wave.setAttribute("aria-valuenow", String(Math.round(t)));
  wave.setAttribute("aria-valuetext", `${fmtDur(t)} / ${fmtDur(st.duration)}`);
  let current = null;
  for (const cue of st.cues) {
    if (cue.start <= t) current = cue;
    else break;
  }
  $("#caption").textContent = current && t < current.end + 0.8 ? current.text : "";
}

function tick() {
  drawWave();
  updateTime();
  if (!$("#audio").paused) st.raf = requestAnimationFrame(tick);
}

function seekTo(clientX) {
  const rect = $("#wave").getBoundingClientRect();
  const ratio = Math.min(1, Math.max(0, (clientX - rect.left) / rect.width));
  const audio = $("#audio");
  if (st.duration) audio.currentTime = ratio * st.duration;
  drawWave();
  updateTime();
}

function setupPlayer() {
  const audio = $("#audio");
  const wave = $("#wave");
  const play = $("#play");
  play.addEventListener("click", () => (audio.paused ? audio.play().catch((e) => toast(e.message, "error")) : audio.pause()));
  audio.addEventListener("play", () => {
    $("#icon-play").hidden = true;
    $("#icon-pause").hidden = false;
    play.setAttribute("aria-label", "Toʻxtatish");
    cancelAnimationFrame(st.raf);
    st.raf = requestAnimationFrame(tick);
  });
  audio.addEventListener("pause", () => {
    $("#icon-play").hidden = false;
    $("#icon-pause").hidden = true;
    play.setAttribute("aria-label", "Ijro etish");
    tick();
  });
  audio.addEventListener("loadedmetadata", () => {
    if (Number.isFinite(audio.duration) && audio.duration > 0) st.duration = audio.duration;
    updateTime();
  });
  let dragging = false;
  wave.addEventListener("pointerdown", (e) => {
    dragging = true;
    wave.setPointerCapture(e.pointerId);
    seekTo(e.clientX);
  });
  wave.addEventListener("pointermove", (e) => { if (dragging) seekTo(e.clientX); });
  wave.addEventListener("pointerup", () => { dragging = false; });
  wave.addEventListener("pointercancel", () => { dragging = false; });
  wave.addEventListener("keydown", (e) => {
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      e.preventDefault();
      audio.currentTime = Math.min(st.duration, Math.max(0, audio.currentTime + (e.key === "ArrowRight" ? 2 : -2)));
      drawWave();
      updateTime();
    } else if (e.key === " " || e.key === "Enter") {
      e.preventDefault();
      play.click();
    }
  });
  let resizeTimer = null;
  window.addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => { st.base = null; drawWave(); }, 120);
  });
  const scheme = window.matchMedia("(prefers-color-scheme: dark)");
  const redraw = () => { st.base = null; drawWave(); };
  if (scheme.addEventListener) scheme.addEventListener("change", redraw);
}

/* ------------------------------------------------------------------ o'z ovozingiz */
async function loadClones() {
  try {
    const data = await api("/api/clones");
    const names = { aisha: "Aisha / VoiceLab", elevenlabs: "ElevenLabs" };
    $("#clones").innerHTML = data.voices.length
      ? data.voices.map((v) => `<tr><td>${esc(v.name)}</td><td>${esc(names[v.engine] || v.engine)}</td>
          <td><code>${esc(v.voice_id)}</code></td><td>${esc(v.consent_by)}</td><td>${esc(fmtTime(v.created_at))}</td></tr>`).join("")
      : `<tr><td colspan="5" class="empty">Hali oʻz ovozingiz yoʻq.</td></tr>`;
  } catch (e) {
    $("#clones").innerHTML = `<tr><td colspan="5" class="empty">${esc(e.message)}</td></tr>`;
  }
}

function setupVoiceForms() {
  const eleven = STATUS.engines.find((e) => e.name === "elevenlabs");
  const blocked = $("#clone-blocked");
  const reasons = [];
  if (!STATUS.auth) reasons.push("Klonlash himoyalangan amal: avval .env faylida ADMIN_PASSWORD oʻrnating va serverni qayta ishga tushiring.");
  if (!eleven || !eleven.available) reasons.push("Klonlash uchun .env faylida ELEVENLABS_API_KEY boʻlishi kerak.");
  if (reasons.length) {
    blocked.hidden = false;
    blocked.textContent = reasons.join(" ");
    $("#clone-form button[type=submit]").disabled = true;
  }

  $("#clone-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = new FormData();
    form.append("name", $("#clone-name").value.trim());
    form.append("consent_by", $("#clone-by").value.trim());
    form.append("consent", $("#clone-consent").checked ? "true" : "false");
    [...$("#clone-files").files].forEach((f) => form.append("files", f));
    await busy(e.submitter || $("#clone-form button[type=submit]"), async () => {
      try {
        const data = await api("/api/voices/clone", { method: "POST", body: form });
        toast(`Ovoz klonlandi: ${data.name}`);
        $("#clone-form").reset();
        loadClones();
        if ($("#engine").value === "elevenlabs") onEngineChange();
      } catch (err) {
        toast(err.message, "error", 7000);
      }
    });
  });

  $("#custom-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = new FormData();
    form.append("engine", $("#custom-engine").value);
    form.append("voice_id", $("#custom-id").value.trim());
    form.append("name", $("#custom-name").value.trim());
    form.append("consent_by", $("#custom-by").value.trim());
    form.append("consent", $("#custom-consent").checked ? "true" : "false");
    await busy(e.submitter || $("#custom-form button[type=submit]"), async () => {
      try {
        await api("/api/voices/custom", { method: "POST", body: form });
        toast("Ovoz roʻyxatga qoʻshildi");
        const engine = $("#custom-engine").value;
        $("#custom-form").reset();
        loadClones();
        if ($("#engine").value === engine) onEngineChange();
      } catch (err) {
        toast(err.message, "error", 7000);
      }
    });
  });
}

/* ------------------------------------------------------------------ ishga tushirish */
async function init() {
  markNav("studio");
  try {
    await loadStatus();
  } catch (e) {
    toast(e.message, "error", 10000);
    return;
  }
  buildChips();

  const savedEngine = store("engine");
  const engine = STATUS.engines.some((e) => e.name === savedEngine && e.available) ? savedEngine : (STATUS.engines.find((e) => e.available) || STATUS.engines[0]).name;
  engineOptions($("#engine"), { selected: engine });
  $("#engine").addEventListener("change", onEngineChange);
  $("#voice").addEventListener("change", () => store("voice." + $("#engine").value, $("#voice").value));
  await onEngineChange();

  const speed = Number(store("speed")) || 1;
  $("#speed").value = String(speed);
  const speedOut = () => { $("#speed-out").textContent = `${Number($("#speed").value).toFixed(2)}×`; };
  speedOut();
  $("#speed").addEventListener("input", () => { speedOut(); store("speed", $("#speed").value); });
  $("#pitch").value = String(Number(store("pitch")) || 0);
  const pitchOut = () => {
    const p = Number($("#pitch").value);
    $("#pitch-out").textContent = p === 0 ? "asl" : p < 0 ? `yoʻgʻonroq ${p}` : `ingichkaroq +${p}`;
  };
  pitchOut();
  $("#pitch").addEventListener("input", () => { pitchOut(); store("pitch", $("#pitch").value); });
  $("#music-volume").addEventListener("input", () => {
    $("#music-volume-out").textContent = `${Math.round(Number($("#music-volume").value) * 100)}%`;
  });
  if (store("readNumbers") === "0") $("#read-numbers").checked = false;
  $("#read-numbers").addEventListener("change", () => store("readNumbers", $("#read-numbers").checked ? "1" : "0"));
  $("#dialog").addEventListener("change", renderSpeakers);

  const draft = store("draft");
  if (draft) $("#text").value = draft;
  $("#text").addEventListener("input", onTextChange);
  $("#text").addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") renderVoice();
  });
  onTextChange();

  $("#examples").addEventListener("change", () => {
    const ex = EXAMPLES[$("#examples").value];
    if (!ex) return;
    $("#text").value = ex.text;
    $("#dialog").checked = ex.dialog;
    $("#examples").value = "";
    onTextChange();
    renderSpeakers();
  });

  $("#music-file").addEventListener("change", async () => {
    const file = $("#music-file").files[0];
    if (!file) return;
    try {
      await uploadMusic(file);
    } catch (e) {
      toast(e.message, "error");
      removeMusic();
    }
  });
  $("#music-remove").addEventListener("click", removeMusic);
  $("#render").addEventListener("click", renderVoice);

  setupPlayer();
  setupVoiceForms();
  $("#voices-panel").addEventListener("toggle", () => { if ($("#voices-panel").open) loadClones(); });
}

init();
