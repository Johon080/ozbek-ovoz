/* Oʻzbek Ovoz sayt vidjeti.
 * Saytingizga qoʻshish:
 *   <script src="https://SIZNING-SERVER/widget.js" defer></script>
 * Ixtiyoriy: data-color="#127F7B" data-label="Yordamchi bilan gaplashish" data-position="left"
 */
(function () {
  if (window.__ozbekOvozWidget) return;
  window.__ozbekOvozWidget = true;

  var script = document.currentScript;
  if (!script) return;
  var origin = new URL(script.src, location.href).origin;
  var color = script.getAttribute("data-color") || "#127F7B";
  var label = script.getAttribute("data-label") || "Yordamchi bilan gaplashish";
  var side = script.getAttribute("data-position") === "left" ? "left" : "right";
  var frame = null;

  var btn = document.createElement("button");
  btn.type = "button";
  btn.setAttribute("aria-label", label);
  btn.setAttribute("aria-expanded", "false");
  btn.title = label;
  btn.innerHTML = '<svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true"><path fill="currentColor" d="M4 4h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-5 4v-4H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zm3 6.5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zm5 0a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zm5 0a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3z"/></svg>';
  var b = btn.style;
  b.position = "fixed";
  b.bottom = "20px";
  b[side] = "20px";
  b.width = "58px";
  b.height = "58px";
  b.borderRadius = "50%";
  b.border = "none";
  b.background = color;
  b.color = "#fff";
  b.cursor = "pointer";
  b.display = "grid";
  b.placeItems = "center";
  b.boxShadow = "0 6px 24px rgba(14, 22, 48, .28)";
  b.zIndex = "2147483000";

  function place() {
    if (!frame) return;
    var small = window.innerWidth < 480;
    var f = frame.style;
    f.width = small ? "calc(100vw - 16px)" : "380px";
    f.height = small ? "calc(100vh - 100px)" : "min(600px, calc(100vh - 110px))";
    f[side] = small ? "8px" : "20px";
  }

  function open() {
    if (!frame) {
      frame = document.createElement("iframe");
      frame.src = origin + "/widget";
      frame.title = label;
      frame.setAttribute("allow", "microphone; autoplay");
      var f = frame.style;
      f.position = "fixed";
      f.bottom = "90px";
      f.border = "1px solid rgba(14, 22, 48, .12)";
      f.borderRadius = "14px";
      f.boxShadow = "0 12px 40px rgba(14, 22, 48, .25)";
      f.background = "#fff";
      f.zIndex = "2147483000";
      document.body.appendChild(frame);
      place();
    }
    frame.style.display = "block";
    btn.setAttribute("aria-expanded", "true");
  }

  function close() {
    if (frame) frame.style.display = "none";
    btn.setAttribute("aria-expanded", "false");
  }

  btn.addEventListener("click", function () {
    if (frame && frame.style.display !== "none") close();
    else open();
  });
  window.addEventListener("message", function (e) {
    if (e.origin === origin && e.data && e.data.type === "ozbek-ovoz:close") {
      close();
      btn.focus();
    }
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && frame && frame.style.display !== "none") close();
  });
  window.addEventListener("resize", place);

  function mount() { document.body.appendChild(btn); }
  if (document.body) mount();
  else document.addEventListener("DOMContentLoaded", mount);
})();
