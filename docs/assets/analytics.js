/* Google Analytics 4 and Microsoft Clarity.
   Loaded from the <head> of the site's pages as a same-origin file, because
   the Content-Security-Policy allows no inline scripts. The ids below are
   public measurement ids, not secrets. */
(function () {
  "use strict";
  // Only the live site is measured. Local copies, the test suite and preview
  // hosts load this file but never load Google Analytics or Clarity, so test
  // runs set no analytics cookies and send no hits.
  var host = window.location.hostname;
  if (host !== "thebookandme.com") return;
  var GA4_ID = "G-931RPLYML2";
  // Microsoft Clarity project id. While it is empty, Clarity is not loaded at all.
  var CLARITY_PROJECT_ID = "zy9rxm8ljy";

  function addScript(src) {
    var s = document.createElement("script");
    s.async = true;
    s.src = src;
    (document.head || document.documentElement).appendChild(s);
    return s;
  }

  if (GA4_ID) {
    window.dataLayer = window.dataLayer || [];
    window.gtag = window.gtag || function () { window.dataLayer.push(arguments); };
    window.gtag("js", new Date());
    // Stripe return links carry a session id that also unlocks the download.
    // Keep that id out of the page and referrer addresses sent to Google.
    var config = {};
    if (new URLSearchParams(window.location.search).has("session_id")) {
      config.page_location = window.location.origin + window.location.pathname;
    }
    try {
      if (document.referrer) {
        var ref = new URL(document.referrer);
        if (ref.searchParams.has("session_id")) config.page_referrer = ref.origin + ref.pathname;
      }
    } catch (_) { /* an unreadable referrer is left as it is */ }
    window.gtag("config", GA4_ID, config);
    addScript("https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(GA4_ID));

    // The home reader has its own anonymous click counter. Load the shared
    // funnel tracker there only for Google Analytics, without counting twice.
    if (!document.querySelector('script[src*="assets/track.js"]')) {
      var t = document.createElement("script");
      t.async = true;
      t.src = "/assets/track.js";
      t.setAttribute("data-ga-only", "1");
      (document.head || document.documentElement).appendChild(t);
    }
  }

  if (CLARITY_PROJECT_ID) {
    window.clarity = window.clarity || function () {
      (window.clarity.q = window.clarity.q || []).push(arguments);
    };
    addScript("https://www.clarity.ms/tag/" + encodeURIComponent(CLARITY_PROJECT_ID));
  }
})();
