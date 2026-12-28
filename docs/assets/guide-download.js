/* /guide/download/: Stripe sends the buyer here with ?session_id=cs_...
   Ask the Worker whether a signed webhook recorded that checkout as a paid
   guide purchase, then offer the file. */
(function () {
  var el = document.getElementById("guide-status");
  var btn = document.getElementById("guide-download");
  var id = new URLSearchParams(location.search).get("session_id") || "";
  if (!el || !btn || !/^cs_[A-Za-z0-9_]+$/.test(id)) return;
  function say(t) { el.textContent = t; }
  function ready() {
    btn.href = "/api/guide/download?session_id=" + encodeURIComponent(id);
    btn.hidden = false;
    say("Payment confirmed. Your guide is ready.");
  }
  function check(n) {
    fetch("/api/guide/status?session_id=" + encodeURIComponent(id), { credentials: "same-origin" })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        if (j && j.paid) {
          if (j.product === "enoch") {
            var t = document.getElementById("guide-title"), l = document.getElementById("guide-thanks");
            if (t) t.textContent = "Your Enoch companion";
            if (l) l.textContent = "Thank you for buying The Book of Enoch Study & Timeline Companion.";
            document.title = document.title.replace("map guide", "Enoch companion");
          } else if (j.product === "dead") {
            var t2 = document.getElementById("guide-title"), l2 = document.getElementById("guide-thanks");
            if (t2) t2.textContent = "Your study packet";
            if (l2) l2.textContent = "Thank you for buying Where Do the Dead Go?";
            document.title = document.title.replace("map guide", "study packet");
          } else if (j.product === "worship") {
            var t3 = document.getElementById("guide-title"), l3 = document.getElementById("guide-thanks");
            if (t3) t3.textContent = "Your sermon packet";
            if (l3) l3.textContent = "Thank you for buying They Hated the Worship — For Pastors Sermon Packet.";
            document.title = document.title.replace("map guide", "sermon packet");
          }
          ready();
          if (typeof window.bookTrackPurchase === "function") {
            window.bookTrackPurchase(id, j, "guide-" + (j.product || "map"), "guide");
          }
        }
        else if (n < 20) setTimeout(function () { check(n + 1); }, 2000);
        else say("We have not seen this payment yet. If you just paid, wait a minute and refresh this page, or use the link in your email.");
      })
      .catch(function () {
        if (n < 20) setTimeout(function () { check(n + 1); }, 2000);
        else say("Could not check the payment just now. Refresh this page in a moment.");
      });
  }
  say("Confirming your payment…");
  check(0);
})();
