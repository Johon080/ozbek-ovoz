/* Boshqa saytlarga qoʻyiladigan yordamchi oynasi (vidjet). */
(function () {
  const w = { sid: null, busy: false, ended: false, audio: null, recorder: null, speak: false };
  try { w.sid = sessionStorage.getItem("ovoz.widget.sid"); } catch (e) { /* xotira yopiq */ }
  w.speak = store("widget.speak") === "1";

  function bubble(role, text, who) {
    const el = document.createElement("div");
    el.className = `bubble ${role}`;
    el.innerHTML = `${who ? `<span class="who">${esc(who)}</span>` : ""}${esc(text)}`;
    $("#log").append(el);
    $("#log").scrollTop = $("#log").scrollHeight;
  }

  function sync() {
    $("#w-msg").disabled = w.ended;
    $("#w-send").disabled = w.ended || w.busy;
    $("#w-mic").disabled = w.ended || (w.busy && !(w.recorder && w.recorder.recording));
    $("#w-speak").setAttribute("aria-pressed", String(w.speak));
    $("#w-speak").classList.toggle("on", w.speak);
  }

  function remember(sid) {
    w.sid = sid || w.sid;
    try { sessionStorage.setItem("ovoz.widget.sid", w.sid || ""); } catch (e) { /* xotira yopiq */ }
  }

  async function run(request, shown) {
    if (w.busy || w.ended) return;
    w.busy = true;
    sync();
    if (shown) bubble("user", shown);
    const typing = document.createElement("div");
    typing.className = "typing";
    typing.innerHTML = "<i></i><i></i><i></i>";
    $("#log").append(typing);
    $("#log").scrollTop = $("#log").scrollHeight;
    try {
      const data = await request();
      remember(data.session_id);
      if (data.heard !== undefined) {
        if (data.heard) bubble("user", data.heard);
        else toast("Ovoz eshitilmadi, qaytadan urinib koʻring.", "error");
      }
      if (data.reply) bubble("agent", data.reply, window.AGENT_NAME);
      if (data.audio_url) {
        if (w.audio) w.audio.pause();
        w.audio = new Audio(data.audio_url);
        w.audio.play().catch(() => {});
      }
      if (data.ended) {
        w.ended = true;
        const again = document.createElement("button");
        again.className = "btn secondary small";
        again.type = "button";
        again.textContent = "Yangi suhbat";
        again.style.alignSelf = "center";
        again.addEventListener("click", () => {
          remember("");
          w.sid = null;
          w.ended = false;
          $("#log").innerHTML = "";
          greet();
          sync();
        });
        $("#log").append(again);
      }
    } catch (e) {
      toast(e.message, "error", 6000);
    } finally {
      typing.remove();
      w.busy = false;
      sync();
    }
  }

  function greet() {
    bubble("agent", `Assalomu alaykum! Men ${window.AGENT_NAME}, sunʼiy intellekt yordamchisiman. ${window.COMPANY} haqida savolingiz boʻlsa, yozing.`, window.AGENT_NAME);
  }

  async function init() {
    let cfg;
    try {
      cfg = await api("/api/widget/config");
    } catch (e) {
      toast(e.message, "error", 10000);
      return;
    }
    window.AGENT_NAME = cfg.agent_name;
    window.COMPANY = cfg.company;
    $("#w-company").textContent = cfg.company;
    $("#w-agent").textContent = `${cfg.agent_name}, sunʼiy intellekt yordamchisi`;
    greet();
    if (cfg.voice_input && VoiceRecorder.supported()) $("#w-mic").hidden = false;

    $("#w-speak").addEventListener("click", () => {
      w.speak = !w.speak;
      store("widget.speak", w.speak ? "1" : "0");
      if (!w.speak && w.audio) w.audio.pause();
      sync();
    });
    $("#w-close").addEventListener("click", () => {
      if (w.audio) w.audio.pause();
      if (window.parent !== window) window.parent.postMessage({ type: "ozbek-ovoz:close" }, "*");
    });
    $("#w-mic").addEventListener("click", async () => {
      if (w.recorder && w.recorder.recording) { w.recorder.stop(); return; }
      if (w.busy || w.ended) return;
      w.recorder = new VoiceRecorder({
        maxSeconds: 30,
        onStop: (blob, ext) => {
          $("#w-mic").classList.remove("recording");
          if (blob.size < 2000) { toast("Yozuv juda qisqa.", "error"); sync(); return; }
          const form = new FormData();
          form.append("file", blob, `ovoz.${ext}`);
          form.append("session_id", w.sid || "");
          form.append("speak", w.speak ? "true" : "false");
          run(() => api("/api/widget/voice", { method: "POST", body: form }));
        },
      });
      try {
        if (w.audio) w.audio.pause();
        await w.recorder.start();
        $("#w-mic").classList.add("recording");
        sync();
      } catch (e) {
        toast(micError(e), "error", 7000);
      }
    });
    const msg = $("#w-msg");
    msg.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        $("#w-form").requestSubmit();
      }
    });
    $("#w-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const text = msg.value.trim();
      if (!text || w.busy || w.ended) return;
      msg.value = "";
      run(() => api("/api/widget/chat", { json: { message: text, session_id: w.sid, speak: w.speak } }), text);
    });
    sync();
  }

  init();
})();
