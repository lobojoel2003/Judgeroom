/* Judgeroom judging: phone-friendly scoring that keeps working when gym Wi-Fi drops.
 *
 * Scores are written to a queue in localStorage first, then sent to the server.
 * Each submission carries a random client_id so retries are idempotent, and the
 * time the judge pressed save, so an older queued copy never overwrites a newer one.
 */
(function () {
  "use strict";

  var KEY = "judgeroom.queue.v1";
  var root = document.querySelector("[data-judge-fair]");
  if (!root) return;
  var FAIR = root.getAttribute("data-judge-fair");
  var API = root.getAttribute("data-api");
  var flushing = false;

  function load() {
    try { return JSON.parse(localStorage.getItem(KEY) || "[]"); } catch (e) { return []; }
  }
  function store(queue) {
    localStorage.setItem(KEY, JSON.stringify(queue));
    render();
  }
  function scores(n) { return n + (n === 1 ? " score" : " scores"); }
  function mine(queue) { return queue.filter(function (i) { return i.fair === FAIR; }); }
  function uuid() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, function (c) {
      var r = (Math.random() * 16) | 0;
      return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
    });
  }

  function render() {
    var queue = mine(load());
    var pending = queue.filter(function (i) { return !i.error; });
    var failed = queue.filter(function (i) { return i.error; });
    var bar = document.querySelector("[data-sync-bar]");
    if (bar) {
      var text = bar.querySelector("[data-sync-text]");
      var retry = bar.querySelector("[data-sync-retry]");
      bar.className = "sync-bar";
      if (failed.length) {
        bar.classList.add("error");
        text.textContent = scores(failed.length) + " not accepted: " + failed[0].error;
      } else if (!navigator.onLine) {
        bar.classList.add("offline");
        text.textContent = pending.length
          ? "Offline. " + scores(pending.length) + " saved on this phone; " +
            (pending.length === 1 ? "it syncs" : "they sync") + " automatically."
          : "Offline. You can keep scoring; scores sync when you reconnect.";
      } else if (pending.length) {
        bar.classList.add("pending");
        text.textContent = "Syncing " + scores(pending.length) + "…";
      } else {
        text.textContent = "Online. Every score is saved.";
      }
      if (retry) retry.hidden = !(pending.length || failed.length);
    }
    document.querySelectorAll("[data-board]").forEach(function (el) {
      var code = el.getAttribute("data-board");
      var item = queue.find(function (i) { return i.payload.project === code; });
      var tick = el.querySelector(".tick");
      if (item && tick) {
        tick.classList.add("queued");
        tick.textContent = "…";
        el.classList.add("done");
      }
    });
  }

  function post(item, timeoutMs) {
    var controller = window.AbortController ? new AbortController() : null;
    var timer = controller && setTimeout(function () { controller.abort(); }, timeoutMs || 10000);
    return fetch(API, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": window.Judgeroom.csrfToken(),
        "X-Requested-With": "fetch"
      },
      body: JSON.stringify(item.payload),
      signal: controller ? controller.signal : undefined
    }).finally(function () { if (timer) clearTimeout(timer); });
  }

  function remove(id) {
    store(load().filter(function (i) { return i.payload.client_id !== id; }));
  }
  function markError(id, message) {
    store(load().map(function (i) {
      if (i.payload.client_id === id) i.error = message;
      return i;
    }));
  }

  async function flush(force) {
    if (flushing || !navigator.onLine) { render(); return; }
    flushing = true;
    try {
      var queue = mine(load()).filter(function (i) { return force || !i.error; });
      for (var n = 0; n < queue.length; n++) {
        var item = queue[n];
        var response;
        try {
          response = await post(item);
        } catch (e) {
          break; // network trouble: keep everything, try again later
        }
        if (response.ok) {
          remove(item.payload.client_id);
          continue;
        }
        if (response.status === 403) {
          markError(item.payload.client_id, "your session expired. Open the sign-in link again.");
          break;
        }
        if (response.status >= 400 && response.status < 500 && response.status !== 408 &&
            response.status !== 429) {
          var data = {};
          try { data = await response.json(); } catch (e) { /* not JSON */ }
          markError(item.payload.client_id, data.error || "rejected (" + response.status + ")");
          continue;
        }
        break; // server error: retry later
      }
    } finally {
      flushing = false;
      render();
    }
  }

  // ---- Scoring form ------------------------------------------------------------
  var form = document.querySelector("[data-score-form]");
  if (form) enhanceScoreForm(form);

  function enhanceScoreForm(form) {
    var crits = Array.prototype.slice.call(form.querySelectorAll("[data-crit]"));
    var totalEl = document.querySelector("[data-total]");
    var submit = document.querySelector("[data-submit]");
    var errorBox = form.querySelector("[data-error]");

    crits.forEach(function (crit) {
      var input = crit.querySelector("input[type=number]");
      var max = parseInt(input.getAttribute("max"), 10);
      var range = crit.querySelector("input[type=range]");
      var display = crit.querySelector("[data-val]");
      crit.querySelector("[data-enhanced]").hidden = false;
      input.closest("[data-plain]").hidden = true;

      function set(value, fromRange) {
        if (value === "" || value === null || isNaN(value)) {
          crit.classList.add("unset");
          display.textContent = "–";
          input.value = "";
          range.style.setProperty("--pct", "0%");
        } else {
          value = Math.max(0, Math.min(max, parseInt(value, 10)));
          crit.classList.remove("unset");
          display.textContent = value;
          input.value = value;
          if (!fromRange) range.value = value;
          range.style.setProperty("--pct", (100 * value / max) + "%");
        }
        crit.querySelectorAll(".quick button").forEach(function (b) {
          b.classList.toggle("on", input.value !== "" && parseInt(b.value, 10) === parseInt(input.value, 10));
        });
        update();
      }
      range.addEventListener("input", function () { set(range.value, true); });
      crit.querySelector("[data-dec]").addEventListener("click", function () {
        set(input.value === "" ? Math.round(max / 2) : parseInt(input.value, 10) - 1);
      });
      crit.querySelector("[data-inc]").addEventListener("click", function () {
        set(input.value === "" ? Math.round(max / 2) : parseInt(input.value, 10) + 1);
      });
      crit.querySelectorAll(".quick button").forEach(function (b) {
        b.addEventListener("click", function () { set(b.value); });
      });
      set(input.value === "" ? "" : input.value);
    });

    function update() {
      var total = 0, missing = 0;
      crits.forEach(function (crit) {
        var v = crit.querySelector("input[type=number]").value;
        if (v === "") missing++; else total += parseInt(v, 10);
      });
      if (totalEl) totalEl.textContent = total;
      if (submit) {
        submit.disabled = missing > 0;
        submit.textContent = missing ? missing + " left to score" : "Save score";
      }
    }

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var points = {};
      var missing = false;
      crits.forEach(function (crit) {
        var input = crit.querySelector("input[type=number]");
        if (input.value === "") missing = true;
        points[crit.getAttribute("data-crit")] = input.value === "" ? null : parseInt(input.value, 10);
      });
      if (missing) return;
      var code = form.getAttribute("data-project");
      var item = {
        fair: FAIR,
        queuedAt: Date.now(),
        payload: {
          project: code,
          client_id: uuid(),
          saved_at: new Date().toISOString(),
          points: points,
          comments: form.querySelector("textarea[name=comments]").value
        }
      };
      // Keep only the newest copy per board.
      var queue = load().filter(function (i) { return !(i.fair === FAIR && i.payload.project === code); });
      queue.push(item);
      store(queue);
      submit.disabled = true;
      submit.textContent = "Saving…";
      var home = form.getAttribute("data-home");
      if (!navigator.onLine) {
        window.location.href = home + "?queued=" + encodeURIComponent(code);
        return;
      }
      post(item, 8000).then(function (response) {
        if (response.ok) {
          remove(item.payload.client_id);
          window.location.href = home + "?saved=" + encodeURIComponent(code);
          return;
        }
        return response.json().catch(function () { return {}; }).then(function (data) {
          if (response.status >= 400 && response.status < 500 && response.status !== 403) {
            remove(item.payload.client_id);
            errorBox.textContent = data.error || "This score was not accepted.";
            errorBox.hidden = false;
            update();
          } else {
            window.location.href = home + "?queued=" + encodeURIComponent(code);
          }
        });
      }).catch(function () {
        window.location.href = home + "?queued=" + encodeURIComponent(code);
      });
    });
  }

  // ---- Judge home: confirmations and offline warm-up ------------------------------
  var params = new URLSearchParams(window.location.search);
  var toast = document.querySelector("[data-toast]");
  if (toast && (params.get("saved") || params.get("queued"))) {
    toast.hidden = false;
    toast.className = "alert " + (params.get("saved") ? "success" : "info");
    toast.textContent = params.get("saved")
      ? "Saved your score for " + params.get("saved") + "."
      : "Saved " + params.get("queued") + " on this phone. It will sync when you're back online.";
    history.replaceState(null, "", window.location.pathname);
  }

  var warm = document.getElementById("warm-urls");
  if (warm && "serviceWorker" in navigator) {
    var urls = JSON.parse(warm.textContent || "[]");
    navigator.serviceWorker.ready.then(function (reg) {
      if (reg.active) reg.active.postMessage({ type: "warm", urls: urls.concat([window.location.pathname]) });
    });
  }

  var retryButton = document.querySelector("[data-sync-retry]");
  if (retryButton) retryButton.addEventListener("click", function () { flush(true); });
  window.addEventListener("online", function () { flush(false); });
  window.addEventListener("offline", render);
  setInterval(function () { flush(false); }, 15000);
  render();
  flush(false);
})();
