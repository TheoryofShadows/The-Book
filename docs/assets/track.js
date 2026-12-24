/* Counts a few clicks, and nothing about the person: a link to the map guide
   (guide_click), a press of a buy button (buy_click), and a choice of a
   support option on /support/ (checkout_click).
   Each sends {event, source page} to this site's own /api/event, which only
   adds one to a daily total. No cookie, no storage, no identifier. A click
   is not a sale; sales are counted by Stripe. */
(function () {
  document.addEventListener("click", function (ev) {
    var a = ev.target && ev.target.closest ? ev.target.closest("a[data-track], button[data-track]") : null;
    if (!a || !navigator.sendBeacon) return;
    try {
      navigator.sendBeacon("/api/event", JSON.stringify({
        e: a.getAttribute("data-track"), s: a.getAttribute("data-src") || "" }));
    } catch (_) { /* counting must never get in the way of the link */ }
  }, true);
})();
