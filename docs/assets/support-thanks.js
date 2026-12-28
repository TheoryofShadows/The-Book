/* /support/thanks/: if Stripe sent us back with a session_id, ask the
   Worker whether that payment was verified by a signed webhook. The
   visible thank-you copy stays; this only confirms when we know. */
(function () {
  var el = document.getElementById("payment-status");
  var id = new URLSearchParams(location.search).get("session_id") || "";
  if (!el || !/^cs_[A-Za-z0-9_]+$/.test(id)) return;
  function say(t) { el.textContent = t; }
  function check(n) {
    fetch("/api/stripe/thanks?session_id=" + encodeURIComponent(id), { credentials: "same-origin" })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        if (j && j.verified) {
          say("Payment confirmed. Stripe will email your receipt.");
          if (typeof window.bookTrackPurchase === "function") {
            window.bookTrackPurchase(id, j, "support-" + ((j.analytics && j.analytics.choice) || "contribution"), "support");
          }
        }
        else if (n < 8) setTimeout(function () { check(n + 1); }, 1500);
        else say("If you just paid, Stripe will email your receipt shortly.");
      })
      .catch(function () {
        if (n < 8) setTimeout(function () { check(n + 1); }, 1500);
      });
  }
  say("Confirming your payment…");
  check(0);
})();
