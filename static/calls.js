/* Qo'ng'iroqlar paneli: telefoniya holati, kampaniyalar, natijalar. */
const CAMPAIGN_STATUS = { running: ["Ishlamoqda", "live"], paused: ["Toʻxtatilgan", ""], done: ["Tugagan", "ok"] };
const DAY_NAMES = ["", "Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"];
const PROGRESS = [
  ["completed", "var(--ishkor)"],
  ["in_progress", "var(--cobalt)"],
  ["calling", "var(--cobalt)"],
  ["retry", "var(--zafar)"],
  ["operator_task", "var(--zafar)"],
  ["failed", "var(--anor)"],
  ["opted_out", "var(--anor)"],
  ["cancelled", "var(--line-strong)"],
];
let activeTab = "calls";

function scenarioLabel(key) {
  const sc = STATUS.scenarios.find((s) => s.key === key);
  return sc ? sc.label : key;
}

function client(row) {
  const name = row.name || row.customer_name || "";
  return `${name ? `${esc(name)}<br>` : ""}<span class="tiny muted">${esc(fmtPhone(row.phone))}</span>`;
}

function emptyRow(cols, text) {
  return `<tr><td colspan="${cols}" class="empty">${esc(text)}</td></tr>`;
}

/* ------------------------------------------------------------------ telefoniya holati */
function renderFacts() {
  const t = STATUS.telephony;
  const days = String(t.days).split(",").map((d) => DAY_NAMES[Number(d)] || d).join(", ");
  const modes = { twilio: "Twilio", asterisk: "Asterisk", none: "Ulanmagan" };
  const facts = [
    ["Ulanish", modes[t.mode] || t.mode],
    ["Holat", t.mode === "none" ? "Oʻchirilgan" : t.configured ? "Sozlangan" : "Kalitlar yetishmaydi"],
    ["Qoʻngʻiroq vaqti", `${t.hours}, ${days}`],
    ["Avtomatik terish", t.dialer ? "Yoqilgan" : "Oʻchirilgan"],
    ["Operator raqami", t.operator ? "Bor" : "Yoʻq"],
    ["Mijozni eshitish", STATUS.stt.available ? "Ishlaydi" : "Kalit kerak"],
    ["Agent ovozi", [STATUS.call_tts.voice, (STATUS.engines.find((e) => e.name === STATUS.call_tts.engine) || {}).label].filter(Boolean).join(", ")],
  ];
  $("#facts").innerHTML = facts.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("");

  const notes = [];
  if (!t.configured) notes.push("Telefon xizmati hali ulanmagan (Twilio yoki Asterisk, qadamlari README faylida). Kampaniyani hozir yaratib qoʻysangiz boʻladi, u telefon ulangach boshlanadi.");
  else if (!t.dialer) notes.push("Avtomatik terish oʻchirilgan. Kampaniyalar ishlashi uchun uni server sozlamalarida yoqing (DIALER_ENABLED).");
  if (!STATUS.stt.available) notes.push("Mijoz gapini tushunish uchun Google yoki ElevenLabs kaliti kerak.");
  const box = $("#tel-callout");
  box.hidden = !notes.length;
  box.innerHTML = notes.map((n) => `<p>${esc(n)}</p>`).join("");
}

/* ------------------------------------------------------------------ kampaniyalar */
function progressBar(c) {
  const total = c.total || 0;
  if (!total) return `<span class="tiny muted">Raqam yoʻq</span>`;
  const parts = PROGRESS.map(([key, color]) => {
    const n = c.stats[key] || 0;
    return n ? `<i style="width:${(n / total) * 100}%;background:${color}" title="${esc((STATUSES[key] || [key])[0])}: ${n}"></i>` : "";
  }).join("");
  const done = (c.stats.completed || 0) + (c.stats.failed || 0) + (c.stats.opted_out || 0) + (c.stats.cancelled || 0);
  return `<div class="progress" role="img" aria-label="${done} / ${total} yakunlangan">${parts}</div>
    <span class="tiny muted">${done} / ${total} yakunlangan${c.stats.retry ? `, ${c.stats.retry} ta qayta uriniladi` : ""}</span>`;
}

async function loadCampaigns() {
  const { campaigns } = await api("/api/campaigns");
  const body = $("#campaigns");
  if (!campaigns.length) {
    body.innerHTML = emptyRow(5, "Hali kampaniya yoʻq. Yuqoridagi formadan mijozlar jadvalini yuklang.");
    return;
  }
  body.innerHTML = campaigns.map((c) => {
    const [label, cls] = CAMPAIGN_STATUS[c.status] || [c.status, ""];
    const toggle = c.status === "running"
      ? `<button class="btn secondary small" type="button" data-act="pause" data-id="${c.id}">Toʻxtatish</button>`
      : `<button class="btn small" type="button" data-act="start" data-id="${c.id}">Boshlash</button>`;
    return `<tr>
      <td>${esc(c.name)}<br><span class="tiny muted">${esc(fmtTime(c.created_at))}</span></td>
      <td>${esc(scenarioLabel(c.scenario))}</td>
      <td style="min-width:200px">${progressBar(c)}</td>
      <td><span class="badge ${cls}">${esc(label)}</span></td>
      <td><div class="actions">${toggle}<a class="btn secondary small" href="/api/campaigns/${c.id}/export.csv">Natijalar (CSV)</a></div></td>
    </tr>`;
  }).join("");
}

async function campaignAction(button) {
  const { act, id } = button.dataset;
  await busy(button, async () => {
    try {
      await api(`/api/campaigns/${id}/${act}`, { method: "POST" });
      toast(act === "start" ? "Kampaniya boshlandi" : "Kampaniya toʻxtatildi");
      await loadCampaigns();
    } catch (e) {
      toast(e.message, "error", 8000);
    }
  });
}

function scenarioNote(select, note) {
  const sc = STATUS.scenarios.find((s) => s.key === select.value);
  note.innerHTML = sc
    ? `${esc(uzText(sc.description))}${sc.columns && sc.columns !== "-" ? `<br><b>Jadval ustunlari:</b> ${esc(sc.columns)}` : ""}`
    : "";
}

async function createCampaign(e) {
  e.preventDefault();
  const scenario = $("#c-scenario").value;
  const instructions = $("#c-instructions").value.trim();
  if (scenario === "erkin" && !instructions) {
    toast("Bu ssenariyda agent nima deyishini «Qoʻshimcha koʻrsatma» ga yozing.", "error", 7000);
    $("#c-instructions").focus();
    return;
  }
  const form = new FormData();
  form.append("name", $("#c-name").value.trim());
  form.append("scenario", scenario);
  form.append("instructions", instructions);
  form.append("tts_engine", $("#c-engine").value);
  form.append("tts_voice", $("#c-engine").value ? $("#c-voice").value : "");
  form.append("file", $("#c-file").files[0]);
  await busy(e.submitter || $("#campaign-form button[type=submit]"), async () => {
    try {
      const r = await api("/api/campaigns", { method: "POST", body: form });
      const report = $("#c-report");
      report.hidden = false;
      report.innerHTML = `<p><b>${r.added} ta raqam qoʻshildi.</b>${r.skipped_count ? ` ${r.skipped_count} ta qator oʻtkazib yuborildi:` : ""}</p>
        ${r.skipped.length ? `<ul>${r.skipped.slice(0, 8).map((s) => `<li>${s.row}-qator: ${esc(s.reason)}</li>`).join("")}</ul>` : ""}
        <p class="muted" style="margin-top:6px">Kampaniya toʻxtatilgan holatda yaratildi. Tayyor boʻlsangiz, roʻyxatdan «Boshlash» ni bosing.</p>`;
      $("#campaign-form").reset();
      scenarioNote($("#c-scenario"), $("#c-scenario-note"));
      await loadCampaigns();
    } catch (err) {
      toast(err.message, "error", 8000);
    }
  });
}

async function testCall(e) {
  e.preventDefault();
  const body = {
    phone: $("#t-phone").value.trim(),
    scenario: $("#t-scenario").value,
    name: $("#t-name").value.trim(),
    vars: parseVars($("#t-vars").value),
  };
  await busy(e.submitter || $("#test-form button[type=submit]"), async () => {
    try {
      await api("/api/calls/test", { json: body });
      toast("Qoʻngʻiroq boshlandi. Telefoningizni oling.");
      if (activeTab === "calls") loadTab();
    } catch (err) {
      toast(err.message, "error", 8000);
    }
  });
}

/* ------------------------------------------------------------------ natijalar */
async function loadCalls() {
  const { calls } = await api("/api/calls?limit=200");
  $("#calls").innerHTML = calls.length
    ? calls.map((c) => `<tr class="clickable" tabindex="0" data-call="${esc(c.id)}">
        <td>${esc(fmtTime(c.updated_at || c.created_at))}</td>
        <td>${client(c)}</td>
        <td>${esc(scenarioLabel(c.scenario))}</td>
        <td>${statusBadge(c.status)}</td>
        <td>${esc(OUTCOMES[c.outcome] || c.outcome || "")}</td>
        <td class="small">${esc((c.summary || "").slice(0, 140))}</td></tr>`).join("")
    : emptyRow(6, "Hali qoʻngʻiroq boʻlmagan.");
}

async function loadTasks() {
  const { calls } = await api("/api/calls?status=operator_task&limit=500");
  const count = $("#tasks-count");
  count.hidden = !calls.length;
  count.textContent = String(calls.length);
  count.className = `badge ${calls.length ? "warn" : ""}`;
  if (activeTab !== "tasks") return;
  $("#tasks").innerHTML = calls.length
    ? calls.map((c) => `<tr>
        <td>${esc(fmtTime(c.next_attempt_at))}</td>
        <td>${client(c)}</td>
        <td class="small">${esc(c.summary || "")}</td>
        <td><div class="actions">
          <button class="btn small" type="button" data-done="${esc(c.id)}">Bajarildi</button>
          <button class="btn secondary small" type="button" data-cancel="${esc(c.id)}">Bekor qilish</button>
        </div></td></tr>`).join("")
    : emptyRow(4, "Operator uchun vazifa yoʻq.");
}

async function loadAppointments() {
  const date = $("#a-date").value;
  const { appointments } = await api(`/api/appointments${date ? `?date=${date}` : ""}`);
  const statuses = { booked: ["Yozilgan", "ok"], cancelled: ["Bekor qilingan", "bad"] };
  $("#appointments").innerHTML = appointments.length
    ? appointments.map((a) => {
      const [label, cls] = statuses[a.status] || [a.status, ""];
      return `<tr>
        <td>${esc(a.start)}</td>
        <td>${esc(a.service)}${a.note ? `<br><span class="tiny muted">${esc(a.note)}</span>` : ""}</td>
        <td>${client(a)}</td>
        <td><span class="badge ${cls}">${esc(label)}</span></td>
        <td>${a.status === "booked" ? `<button class="btn secondary small" type="button" data-appt="${a.id}">Bekor qilish</button>` : ""}</td></tr>`;
    }).join("")
    : emptyRow(5, date ? "Bu kunga hech kim yozilmagan." : "Hali hech kim yozilmagan.");
}

async function loadPromises() {
  const { promises } = await api("/api/promises");
  $("#promises").innerHTML = promises.length
    ? promises.map((p) => `<tr>
        <td>${esc(p.date)}</td>
        <td>${p.amount ? `${fmtNum(p.amount)} soʻm` : ""}</td>
        <td>${client(p)}</td>
        <td class="small">${esc(p.note || "")}</td>
        <td>${esc(fmtTime(p.created_at))}</td></tr>`).join("")
    : emptyRow(5, "Hali toʻlov vaʼdasi yozilmagan.");
}

async function loadOptouts() {
  const { optouts } = await api("/api/optouts");
  $("#optouts").innerHTML = optouts.length
    ? optouts.map((o) => `<tr>
        <td>${esc(fmtPhone(o.phone))}</td>
        <td class="small">${esc(o.reason || "")}</td>
        <td>${esc(fmtTime(o.created_at))}</td>
        <td><button class="btn secondary small" type="button" data-unopt="${esc(o.phone)}">Roʻyxatdan chiqarish</button></td></tr>`).join("")
    : emptyRow(4, "Roʻyxat boʻsh.");
}

const LOADERS = { calls: loadCalls, tasks: loadTasks, appointments: loadAppointments, promises: loadPromises, optouts: loadOptouts };

async function loadTab() {
  try {
    await LOADERS[activeTab]();
  } catch (e) {
    toast(e.message, "error");
  }
}

function selectTab(name) {
  activeTab = name;
  $$(".tabs [role=tab]").forEach((t) => {
    t.setAttribute("aria-selected", String(t.dataset.tab === name));
    t.tabIndex = t.dataset.tab === name ? 0 : -1;
  });
  $$("[data-panel]").forEach((p) => { p.hidden = p.dataset.panel !== name; });
  loadTab();
}

/* ------------------------------------------------------------------ qo'ng'iroq tafsiloti */
async function openCall(id) {
  try {
    const c = await api(`/api/calls/${encodeURIComponent(id)}`);
    const vars = Object.entries(c.vars || {}).filter(([k]) => !k.startsWith("_"));
    const rows = [
      ["Telefon", fmtPhone(c.phone)], ["Ism", c.name], ["Ssenariy", scenarioLabel(c.scenario)],
      ["Yoʻnalish", c.direction === "inbound" ? "Kiruvchi" : "Chiquvchi"],
      ["Natija", OUTCOMES[c.outcome] || c.outcome], ["Urinishlar", c.attempts],
      ["Davomiylik", c.duration ? `${Math.round(c.duration)} soniya` : ""],
      ["Keyingi urinish", ["pending", "retry", "operator_task"].includes(c.status) ? fmtTime(c.next_attempt_at) : ""],
      ...vars,
    ].filter(([, v]) => v !== "" && v !== null && v !== undefined);
    const transcript = (c.transcript || []).map((t) => (t.role === "event"
      ? `<div class="note event">${esc(t.text)}</div>`
      : `<div class="bubble ${t.role === "agent" ? "agent" : "user"}"><span class="who">${t.role === "agent" ? esc(STATUS.agent_name) : "Mijoz"}, ${t.t} s</span>${esc(t.text)}</div>`)).join("");
    $("#d-title").textContent = c.name || c.phone || "Qoʻngʻiroq";
    $("#d-body").innerHTML = `
      <div class="row" style="margin-bottom:14px">${statusBadge(c.status)}
        ${["pending", "retry", "operator_task"].includes(c.status) ? `<button class="btn secondary small" type="button" data-cancel="${esc(c.id)}">Qoʻngʻiroqni bekor qilish</button>` : ""}</div>
      <dl class="kv">${rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
      ${c.summary ? `<p style="margin-top:14px">${esc(c.summary)}</p>` : ""}
      <h3 style="margin-top:20px">Suhbat</h3>
      <div class="transcript">${transcript || `<p class="muted small">Suhbat yozuvi yoʻq.</p>`}</div>`;
    const dialog = $("#call-dialog");
    if (!dialog.open) dialog.showModal();
  } catch (e) {
    toast(e.message, "error");
  }
}

async function postAndRefresh(url, message, opts = { method: "POST" }) {
  try {
    await api(url, opts);
    toast(message);
    await loadTab();
    if (activeTab !== "tasks") loadTasks().catch(() => {});
  } catch (e) {
    toast(e.message, "error");
  }
}

/* ------------------------------------------------------------------ ishga tushirish */
async function refresh() {
  if (document.hidden) return;
  try {
    await Promise.all([loadCampaigns(), loadTasks()]);
    if (activeTab === "calls") await loadCalls();
  } catch (e) {
    /* tarmoq uzilsa keyingi safar qayta uriniladi */
  }
}

async function init() {
  try {
    await loadStatus();
  } catch (e) {
    showLocked("Sahifa ochilmadi", e.message, [], init);
    return;
  }
  const missing = [!STATUS.features.calls && "Panel paroli: mijozlarning telefon raqami va maʼlumotlari himoyalangan boʻlishi shart", !STATUS.features.agent && "Claude API kaliti", !STATUS.telephony.configured && "Telefon xizmati: Twilio yoki Asterisk"].filter(Boolean);
  if (!STATUS.features.calls || !STATUS.features.agent) {
    showLocked("Qoʻngʻiroqlar hali ulanmagan", "Agent mijozlar roʻyxatiga ruxsat etilgan soatlarda oʻzi qoʻngʻiroq qiladi va natijani yozib boradi. Ishlashi uchun sayt egasi serverga quyidagilarni qoʻshishi kerak:", missing);
    return;
  }
  $("#content").hidden = false;
  renderFacts();
  const scenarioOpts = STATUS.scenarios.map((s) => `<option value="${esc(s.key)}">${esc(s.label)}</option>`).join("");
  $("#c-scenario").innerHTML = scenarioOpts;
  $("#t-scenario").innerHTML = scenarioOpts;
  $("#c-scenario").value = "qarz";
  $("#t-scenario").value = "zapis";
  scenarioNote($("#c-scenario"), $("#c-scenario-note"));
  $("#c-scenario").addEventListener("change", () => scenarioNote($("#c-scenario"), $("#c-scenario-note")));
  engineOptions($("#c-engine"), { includeDefault: true, selected: "" });
  const loadVoices = () => voiceOptions($("#c-voice"), $("#c-engine").value).catch((e) => toast(e.message, "error"));
  $("#c-engine").addEventListener("change", loadVoices);
  loadVoices();

  $("#campaign-form").addEventListener("submit", createCampaign);
  $("#campaign-form").addEventListener("reset", () => { $("#c-file-name").textContent = "Fayl tanlanmagan"; });
  $("#c-file").addEventListener("change", (e) => { $("#c-file-name").textContent = e.target.files[0] ? e.target.files[0].name : "Fayl tanlanmagan"; });
  $("#test-form").addEventListener("submit", testCall);
  $("#campaigns").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-act]");
    if (b) campaignAction(b);
  });
  $$(".tabs [role=tab]").forEach((t) => t.addEventListener("click", () => selectTab(t.dataset.tab)));
  $(".tabs").addEventListener("keydown", (e) => {
    const all = $$(".tabs [role=tab]");
    const now = all.findIndex((t) => t.dataset.tab === activeTab);
    const to = { ArrowRight: now + 1, ArrowLeft: now - 1, Home: 0, End: all.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    const next = all[(to + all.length) % all.length];
    selectTab(next.dataset.tab);
    next.focus();
  });
  $("#a-date").addEventListener("change", loadTab);
  $("#a-all").addEventListener("click", () => { $("#a-date").value = ""; loadTab(); });
  $("#optout-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await postAndRefresh("/api/optouts", "Raqam roʻyxatga qoʻshildi",
      { json: { phone: $("#o-phone").value.trim(), reason: $("#o-reason").value.trim() || "qoʻlda qoʻshildi" } });
    $("#optout-form").reset();
  });

  document.addEventListener("click", (e) => {
    const t = e.target;
    const row = t.closest("tr[data-call]");
    if (t.closest("button[data-done]")) postAndRefresh(`/api/calls/${t.closest("button").dataset.done}/done`, "Vazifa bajarildi");
    else if (t.closest("button[data-cancel]")) {
      const id = t.closest("button").dataset.cancel;
      postAndRefresh(`/api/calls/${id}/cancel`, "Qoʻngʻiroq bekor qilindi").then(() => {
        if ($("#call-dialog").open) openCall(id);
      });
    } else if (t.closest("button[data-appt]")) postAndRefresh(`/api/appointments/${t.closest("button").dataset.appt}/cancel`, "Yozilish bekor qilindi");
    else if (t.closest("button[data-unopt]")) {
      postAndRefresh(`/api/optouts/${encodeURIComponent(t.closest("button").dataset.unopt)}`, "Raqam roʻyxatdan chiqarildi", { method: "DELETE" });
    } else if (row) openCall(row.dataset.call);
  });
  document.addEventListener("keydown", (e) => {
    const row = e.target.closest && e.target.closest("tr[data-call]");
    if (row && (e.key === "Enter" || e.key === " ")) {
      e.preventDefault();
      openCall(row.dataset.call);
    }
  });
  $("#d-close").addEventListener("click", () => $("#call-dialog").close());

  await refresh();
  setInterval(refresh, 10000);
}

init();
