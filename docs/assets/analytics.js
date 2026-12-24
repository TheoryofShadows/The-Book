/* Google Analytics 4, and Microsoft Clarity once its project id is filled in.
   Loaded from the <head> of the site's pages as a same-origin file, because
   the Content-Security-Policy allows no inline scripts. The ids below are
   public measurement ids, not secrets. */
(function () {
  "use strict";
  var GA4_ID = "G-931RPLYML2";
  // Microsoft Clarity project id. Left empty until it is known; while it is
  // empty, Clarity is not loaded at all.
  var CLARITY_PROJECT_ID = "";

  function addScript(src) {
    var s = document.createElement("script");
    s.async = true;
    s.src = src;
    (document.head || document.documentElement).appendChild(s);
  }

  if (GA4_ID) {
    window.dataLayer = window.dataLayer || [];
    window.gtag = window.gtag || function () { window.dataLayer.push(arguments); };
    window.gtag("js", new Date());
    window.gtag("config", GA4_ID);
    addScript("https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(GA4_ID));
  }

  if (CLARITY_PROJECT_ID) {
    window.clarity = window.clarity || function () {
      (window.clarity.q = window.clarity.q || []).push(arguments);
    };
    addScript("https://www.clarity.ms/tag/" + encodeURIComponent(CLARITY_PROJECT_ID));
  }
})();
