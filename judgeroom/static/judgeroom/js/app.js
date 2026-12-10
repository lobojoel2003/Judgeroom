/* Judgeroom: small progressive enhancements shared by every page. */
(function () {
  "use strict";

  function csrfToken() {
    var match = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
    if (match) return decodeURIComponent(match[1]);
    var meta = document.querySelector("meta[name=csrf-token]");
    return meta ? meta.content : "";
  }
  window.Judgeroom = window.Judgeroom || {};
  window.Judgeroom.csrfToken = csrfToken;

  // htmx: send the CSRF token with every request.
  document.addEventListener("htmx:configRequest", function (event) {
    event.detail.headers["X-CSRFToken"] = csrfToken();
  });

  // Safety questions: the server decides which follow-up questions apply.
  document.body.addEventListener("jr:questions", function (event) {
    var detail = event.detail || {};
    var visible = new Set(detail.visible || (detail.value && detail.value.visible) || []);
    document.querySelectorAll("[data-question]").forEach(function (el) {
      el.hidden = !visible.has(el.getAttribute("data-question"));
    });
  });

  // Highlight questions answered "yes".
  function markQuestion(question) {
    var yes = question.querySelector("input[value=yes]");
    question.classList.toggle("yes", !!(yes && yes.checked));
  }
  document.querySelectorAll(".question").forEach(markQuestion);
  document.addEventListener("change", function (event) {
    var question = event.target.closest && event.target.closest(".question");
    if (question) markQuestion(question);
  });

  // Copy-to-clipboard buttons.
  document.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest("[data-copy]");
    if (!button) return;
    event.preventDefault();
    var text = button.getAttribute("data-copy");
    var done = function () {
      var label = button.textContent;
      button.textContent = "Copied";
      setTimeout(function () { button.textContent = label; }, 1600);
    };
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(done);
  });

  // Confirmation prompts for destructive actions.
  document.addEventListener("submit", function (event) {
    var message = event.target.getAttribute("data-confirm");
    if (message && !window.confirm(message)) event.preventDefault();
  });

  // Auto-submit selects and checkboxes marked data-autosubmit (no-JS fallback is a button).
  document.addEventListener("change", function (event) {
    var form = event.target.closest && event.target.closest("form[data-autosubmit]");
    if (form && !form.hasAttribute("hx-post")) form.requestSubmit();
  });

  // Sign-out clears cached judging pages so the next person on this device sees nothing.
  document.addEventListener("submit", function (event) {
    if (!event.target.matches("[data-logout]")) return;
    try {
      var queue = JSON.parse(localStorage.getItem("judgeroom.queue.v1") || "[]");
      if (queue.length && !window.confirm(
        (queue.length === 1 ? "1 score has" : queue.length + " scores have") +
        " not synced yet. Sign out anyway? Unsynced scores stay on this device."
      )) { event.preventDefault(); return; }
    } catch (e) { /* ignore */ }
    if (window.caches) {
      caches.keys().then(function (keys) {
        keys.filter(function (k) { return k.indexOf("jr-pages") === 0; })
          .forEach(function (k) { caches.delete(k); });
      });
    }
  });

  // Service worker for offline judging.
  if ("serviceWorker" in navigator && document.body.getAttribute("data-sw") === "on") {
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(function () {});
  }
})();
