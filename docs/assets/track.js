/* Counts a few clicks, and nothing about the person: a link to the map guide
   (guide_click), a press of a buy button (buy_click), and a choice of a
   support option on /support/ (checkout_click).
   Each sends {event, source page} to this site's own /api/event, which only
   adds one to a daily total. No cookie, no storage, no identifier. A click
   is not a sale; sales are counted by Stripe.
   On the live site, funnel steps are also sent to Google Analytics. */
(function () {
  var me = document.currentScript;
  var gaOnly = !!(me && me.getAttribute("data-ga-only"));

  function ga(name, params) {
    try {
      if (window.location.hostname !== "thebookandme.com" || typeof window.gtag !== "function") return false;
      var p = params || {};
      p.transport_type = "beacon";
      window.gtag("event", name, p);
      return true;
    } catch (_) { return false; /* counting must never get in the way of the link */ }
  }

  function target(value) {
    try {
      var u = new URL(value, window.location.href);
      if (u.origin !== window.location.origin) return null;
      return u.pathname;
    } catch (_) { return null; }
  }

  function checkout(value, src) {
    var path = value ? target(value) : null;
    var m = path && /^\/guide\/go\/([a-z0-9-]+)\/?$/.exec(path);
    if (!m) return false;
    ga("checkout_start", { guide: m[1], source: src || "" });
    return true;
  }

  document.addEventListener("click", function (ev) {
    var a = ev.target && ev.target.closest ? ev.target.closest("a[data-track], button[data-track]") : null;
    if (!a || gaOnly || !navigator.sendBeacon) return;
    try {
      navigator.sendBeacon("/api/event", JSON.stringify({
        e: a.getAttribute("data-track"), s: a.getAttribute("data-src") || "" }));
    } catch (_) { /* counting must never get in the way of the link */ }
  }, true);

  document.addEventListener("click", function (ev) {
    try {
      var a = ev.target && ev.target.closest ? ev.target.closest("a[href]") : null;
      if (!a) return;
      var path = target(a.getAttribute("href"));
      var kind = a.getAttribute("data-track") || "";
      var src = a.getAttribute("data-src") || "";
      if (checkout(a.getAttribute("href"), src)) return;
      var m = path && /^\/support\/go\/([a-z0-9-]+)\/?$/.exec(path);
      if (m) ga("support_click", { support_option: m[1], source: src || "" });
      else if (path === "/support/" || path === "/support" || path === "/support/index.html" || kind === "support_click") {
        ga("support_click", { support_option: "support_page", source: src || "" });
      }
    } catch (_) { /* counting must never get in the way of the link */ }
  }, true);

  // Buy buttons are POST forms. The submit event covers both a click and the
  // keyboard, and fires once for each checkout.
  document.addEventListener("submit", function (ev) {
    try {
      var f = ev.target;
      if (!f || !f.getAttribute) return;
      var btn = f.querySelector("[data-track]");
      checkout(f.getAttribute("action"), btn ? btn.getAttribute("data-src") : "");
    } catch (_) { /* counting must never get in the way of the form */ }
  }, true);

  if (/^\/guide\/(index\.html)?$/.test(window.location.pathname)) ga("guide_view");

  var sent = {};
  window.bookTrackPurchase = function (id, payment, item, category) {
    try {
      if (window.location.hostname !== "thebookandme.com" || typeof window.gtag !== "function") return;
      if (!payment || id.indexOf("cs_live_") !== 0) return;
      var p = payment.analytics;
      if (!p || typeof p.amount_cents !== "number" || !p.currency) return;
      // Buyers reuse the emailed download link. Only a recent payment is a new purchase.
      if (typeof p.created_at !== "number" || Date.now() - p.created_at > 48 * 60 * 60 * 1000) return;
      if (sent[id]) return;
      sent[id] = true;
      // The Stripe session id unlocks the download, so send only a hash of it.
      window.crypto.subtle.digest("SHA-256", new TextEncoder().encode("thebookandme-purchase:" + id))
        .then(function (buf) {
          var tx = Array.prototype.map.call(new Uint8Array(buf), function (x) {
            return ("0" + x.toString(16)).slice(-2);
          }).join("");
          var key = "ga4-purchase-" + tx;
          try {
            if (window.localStorage.getItem(key) || window.sessionStorage.getItem(key)) return;
          } catch (_) { /* Google Analytics also deduplicates transaction ids */ }
          var value = p.amount_cents / 100;
          var currency = String(p.currency).toUpperCase();
          if (ga("purchase", {
            transaction_id: tx, value: value, currency: currency,
            items: [{ item_id: item, item_name: item, item_category: category, price: value, quantity: 1 }]
          })) {
            try { window.localStorage.setItem(key, "1"); } catch (_) {}
            try { window.sessionStorage.setItem(key, "1"); } catch (_) {}
          }
        })
        .catch(function () { /* never interrupt the download or thank-you page */ });
    } catch (_) { /* never interrupt the download or thank-you page */ }
  };
})();
