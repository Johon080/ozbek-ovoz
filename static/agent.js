/* Agentni sinash: telefon yoki sayt suhbatini brauzerda simulyatsiya qiladi. */
const VAR_EXAMPLES = {
  qarz: "summa: 1 250 000 soʻm\nmuddat: 2026-12-10\nshartnoma: 45/2026",
  eslatma: "voqea: stomatolog qabuli\nvaqt: 2026-12-20 14:30\nmanzil: Chilonzor tumani, 9-kvartal",
  zapis: "xizmat: soch olish",
  maslahatchi: "",
  erkin: "",
};
const INSTR_EXAMPLES = {
  erkin: "Mijozdan yangi filialimiz xizmatlari haqida 3 ta qisqa savol soʻrang: qaysi xizmatdan foydalanadi, nimasi yoqadi, nimani yaxshilash kerak. Javoblarni save_note bilan saqlang.",
};
const DEFAULT_CHANNEL = { qarz: "phone", eslatma: "phone", zapis: "phone", maslahatchi: "web", erkin: "phone" };

const chat = { sid: null, ended: false, busy: false, audio: null, recorder: null };

function channel() {
  return $("input[name=channel]:checked").value;
}

function payload() {
  return {
    scenario: $("#scenario").value,
    channel: channel(),
    name: $("#name").value.trim(),
    phone: $("#phone").value.trim(),
    vars: parseVars($("#vars").value),
    instructions: $("#instructions").value.trim(),
    speak: $("#speak").checked,
    engine: $("#engine").value || null,
    voice: $("#voice").value || null,
  };
}

/* ------------------------------------------------------------------ suhbat oynasi */
function scrollLog() {
  const log = $("#log");
  log.scrollTop = log.scrollHeight;
}

function addBubble(role, text) {
  const el = document.createElement("div");
  el.className = `bubble ${role}`;
  el.innerHTML = `<span class="who">${role === "agent" ? esc(STATUS.agent_name) : "Mijoz"}</span>${esc(text)}`;
  $("#log").append(el);
  scrollLog();
}

function addNote(text, kind = "") {
  const el = document.createElement("div");
  el.className = `note ${kind}`;
  el.textContent = text;
  $("#log").append(el);
  scrollLog();
}

function eventText(ev) {
  const i = ev.input || {};
  const label = TOOLS[ev.tool] || ev.tool;
  switch (ev.tool) {
    case "record_payment_promise":
      return `${label}: ${i.date || ""}${i.amount ? `, ${fmtNum(i.amount)} soʻm` : ""}`;
    case "get_free_slots":
      return `${label}: ${i.date || ""}`;
    case "book_appointment":
      return `${label}: ${i.start || ""}${i.service ? `, ${i.service}` : ""}`;
    case "schedule_callback":
      return `${label}: ${i.when || ""}${i.by === "operator" ? " (operator qiladi)" : ""}`;
    case "confirm_reminder": {
      const s = { confirmed: "keladi", rescheduled: "vaqtni koʻchirdi", cancelled: "bekor qildi" };
      return `${label}: ${s[i.status] || i.status || ""}`;
    }
    case "save_note":
      return `${label}: ${i.text || ""}`;
    case "transfer_to_human":
      return `${label}. Sinov rejimida ulanmaydi.`;
    default:
      return label;
  }
}

function addResult(data) {
  const el = document.createElement("div");
  el.className = "result-card";
  el.innerHTML = `<h3>Suhbat yakunlandi: ${esc(OUTCOMES[data.outcome] || data.outcome || "natija yoʻq")}</h3>
    ${data.summary ? `<p class="small" style="margin-top:6px">${esc(data.summary)}</p>` : ""}
    <button class="btn secondary small" type="button" style="margin-top:10px">Yangi suhbat</button>`;
  $("button", el).addEventListener("click", reset);
  $("#log").append(el);
  scrollLog();
}

function showEmpty() {
  const log = $("#log");
  log.innerHTML = "";
  const box = document.createElement("div");
  box.className = "empty";
  box.id = "chat-empty";
  if (channel() === "phone") {
    box.innerHTML = `<p>Qoʻngʻiroqni boshlang: agent birinchi boʻlib salomlashadi. Keyin mijoz oʻrnida javob bering.</p>
      <button class="btn" type="button" style="margin-top:14px">Qoʻngʻiroqni boshlash</button>`;
    $("button", box).addEventListener("click", () => send("__start__"));
  } else {
    box.innerHTML = `<p>Saytga kirgan mijoz kabi savol yozing. Masalan: «Ertaga soat nechada boʻsh joy bor?»</p>`;
  }
  log.append(box);
}

function clearEmpty() {
  const el = $("#chat-empty");
  if (el) el.remove();
}

function setState(kind) {
  const el = $("#chat-state");
  const map = { idle: ["Kutmoqda", ""], busy: ["Javob yozmoqda", "live"], listen: ["Tinglamoqda", "warn"], ended: ["Yakunlandi", "ok"] };
  const [label, cls] = map[kind] || map.idle;
  el.textContent = label;
  el.className = `badge ${cls}`;
  const off = chat.ended;
  $("#msg").disabled = off;
  $("#send").disabled = off || chat.busy;
  $("#mic").disabled = off || (chat.busy && !(chat.recorder && chat.recorder.recording)) || !voiceInputReady();
}

function playReply(url) {
  if (chat.audio) chat.audio.pause();
  chat.audio = new Audio(url);
  chat.audio.play().catch(() => { /* brauzer avtomatik ijroni to'xtatgan bo'lishi mumkin */ });
}

function handleReply(data) {
  chat.sid = data.session_id || chat.sid;
  if (data.heard !== undefined) {
    if (data.heard) addBubble("user", data.heard);
    else toast("Ovoz eshitilmadi. Yaqinroq gapirib, qayta urinib koʻring.", "error");
  }
  if (data.reply) addBubble("agent", data.reply);
  (data.events || []).filter((ev) => ev.tool !== "end_call").forEach((ev) => addNote(eventText(ev), "event"));
  if (data.audio_url) playReply(data.audio_url);
  if (data.tts_error) toast(`Javob ovozga aylantirilmadi: ${data.tts_error}`, "error", 7000);
  if (data.ended) {
    chat.ended = true;
    addResult(data);
  }
}

async function run(request) {
  if (chat.busy || chat.ended) return;
  chat.busy = true;
  setState("busy");
  clearEmpty();
  const typing = document.createElement("div");
  typing.className = "typing";
  typing.setAttribute("aria-label", "Agent yozmoqda");
  typing.innerHTML = "<i></i><i></i><i></i>";
  $("#log").append(typing);
  scrollLog();
  try {
    handleReply(await request());
  } catch (e) {
    toast(e.message, "error", 8000);
  } finally {
    typing.remove();
    chat.busy = false;
    setState(chat.ended ? "ended" : "idle");
  }
}

function send(message) {
  if (message !== "__start__") addBubble("user", message);
  return run(() => api("/api/agent/chat", { json: { message, session_id: chat.sid, ...payload() } }));
}

function sendVoice(blob, ext) {
  if (blob.size < 2000) {
    toast("Yozuv juda qisqa. Tugmani bosib, gapirib, keyin yana bosing.", "error");
    setState("idle");
    return;
  }
  const p = payload();
  const form = new FormData();
  form.append("file", blob, `ovoz.${ext}`);
  form.append("session_id", chat.sid || "");
  form.append("scenario", p.scenario);
  form.append("channel", p.channel);
  form.append("name", p.name);
  form.append("phone", p.phone);
  form.append("vars", JSON.stringify(p.vars));
  form.append("instructions", p.instructions);
  form.append("speak", p.speak ? "true" : "false");
  form.append("engine", p.engine || "");
  form.append("voice", p.voice || "");
  return run(() => api("/api/agent/voice", { method: "POST", body: form }));
}

function reset() {
  if (chat.audio) chat.audio.pause();
  if (chat.recorder) chat.recorder.stop();
  Object.assign(chat, { sid: null, ended: false, busy: false, audio: null });
  showEmpty();
  setState("idle");
  updateHead();
}

function settingsChanged() {
  if (chat.sid || chat.ended) {
    reset();
    addNote("Sozlamalar oʻzgardi, yangi suhbat boshlandi.");
  } else {
    showEmpty();
  }
  updateHead();
}

function updateHead() {
  const sc = STATUS.scenarios.find((s) => s.key === $("#scenario").value);
  $("#agent-title").textContent = STATUS.agent_name;
  $("#chat-sub").textContent = `${sc ? sc.label : ""}, ${channel() === "phone" ? "telefon qoʻngʻirogʻi" : "sayt chati"}`;
}

/* ------------------------------------------------------------------ sozlamalar */
function onScenarioChange(first = false) {
  const key = $("#scenario").value;
  const sc = STATUS.scenarios.find((s) => s.key === key);
  $("#scenario-note").innerHTML = sc
    ? `${esc(uzText(sc.description))}${sc.columns && sc.columns !== "-" ? `<br><b>Jadval ustunlari:</b> ${esc(sc.columns)}` : ""}`
    : "";
  const vars = $("#vars");
  if (first ? !vars.value : Object.values(VAR_EXAMPLES).includes(vars.value) || !vars.value) vars.value = VAR_EXAMPLES[key] || "";
  const ins = $("#instructions");
  if (!ins.value || Object.values(INSTR_EXAMPLES).includes(ins.value)) ins.value = INSTR_EXAMPLES[key] || "";
  const ch = DEFAULT_CHANNEL[key] || "phone";
  $(`input[name=channel][value=${ch}]`).checked = true;
  store("agent.scenario", key);
  if (!first) settingsChanged();
}

function voiceInputReady() {
  return VoiceRecorder.supported() && STATUS.stt.available;
}

async function onMic() {
  if (chat.recorder && chat.recorder.recording) {
    chat.recorder.stop();
    return;
  }
  if (chat.busy || chat.ended) return;
  chat.recorder = new VoiceRecorder({
    maxSeconds: 30,
    onStop: (blob, ext) => {
      $("#mic").classList.remove("recording");
      $("#mic").setAttribute("aria-label", "Mikrofonga gapirish");
      sendVoice(blob, ext);
    },
  });
  try {
    if (chat.audio) chat.audio.pause();
    await chat.recorder.start();
    $("#mic").classList.add("recording");
    $("#mic").setAttribute("aria-label", "Yozishni tugatish");
    setState("listen");
  } catch (e) {
    toast(micError(e), "error", 8000);
  }
}

async function init() {
  try {
    await loadStatus();
  } catch (e) {
    showLocked("Sahifa ochilmadi", e.message, [], init);
    return;
  }
  if (!STATUS.features.agent) {
    showLocked("Agent hali ulanmagan", "Agent mijoz bilan oʻzbekcha gaplashadi: savolga javob beradi, qabulga yozadi, toʻlovni eslatadi. Ishlashi uchun sayt egasi serverga quyidagini qoʻshishi kerak:", ["Claude API kaliti"]);
    return;
  }
  $("#content").hidden = false;
  if (window.matchMedia("(max-width: 900px)").matches) $("#setup").open = false;      // telefonda suhbat birinchi koʻrinadi

  $("#scenario").innerHTML = STATUS.scenarios.map((s) => `<option value="${esc(s.key)}">${esc(s.label)}</option>`).join("");
  const saved = store("agent.scenario");
  if (saved && STATUS.scenarios.some((s) => s.key === saved)) $("#scenario").value = saved;
  onScenarioChange(true);
  $("#scenario").addEventListener("change", () => onScenarioChange(false));
  $$("input[name=channel]").forEach((r) => r.addEventListener("change", settingsChanged));
  ["#name", "#phone", "#vars", "#instructions"].forEach((sel) => $(sel).addEventListener("change", settingsChanged));

  engineOptions($("#engine"), { includeDefault: true, selected: store("agent.engine") || "" });
  const loadVoices = async () => {
    store("agent.engine", $("#engine").value);
    try {
      await voiceOptions($("#voice"), $("#engine").value, store("agent.voice." + $("#engine").value));
    } catch (e) {
      toast(e.message, "error");
    }
  };
  $("#engine").addEventListener("change", loadVoices);
  $("#voice").addEventListener("change", () => store("agent.voice." + $("#engine").value, $("#voice").value));
  await loadVoices();
  if (store("agent.speak") === "0") $("#speak").checked = false;
  const syncSpeak = () => { $("#voice-fields").hidden = !$("#speak").checked; };
  syncSpeak();
  $("#speak").addEventListener("change", () => { store("agent.speak", $("#speak").checked ? "1" : "0"); syncSpeak(); });

  const mic = $("#mic");
  if (!VoiceRecorder.supported()) mic.title = "Bu brauzer ovoz yozishni qoʻllamaydi";
  else if (!STATUS.stt.available) mic.title = "Ovozni tanish uchun .env da ELEVENLABS_API_KEY yoki GEMINI_API_KEY kerak";
  mic.addEventListener("click", onMic);

  const msg = $("#msg");
  const grow = () => { msg.style.height = "auto"; msg.style.height = `${Math.min(msg.scrollHeight, 140)}px`; };
  msg.addEventListener("input", grow);
  msg.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      $("#chat-form").requestSubmit();
    }
  });
  $("#chat-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const text = msg.value.trim();
    if (!text || chat.busy || chat.ended) return;
    msg.value = "";
    grow();
    send(text);
  });
  $("#reset").addEventListener("click", reset);
  reset();
}

init();
