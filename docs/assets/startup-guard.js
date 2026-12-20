/* Startup guard for the reader.
   If the main application bundle cannot load or throws before routing,
   replace the otherwise-empty screen with a useful, actionable diagnostic. */
(function () {
  "use strict";
  var main = document.getElementById("main");
  if (!main) return;
  var shown = false;
  function report(message) {
    if (shown) return;
    shown = true;
    main.innerHTML = "";
    var wrap = document.createElement("section");
    wrap.className = "wrap";
    var heading = document.createElement("h1");
    heading.textContent = "The reader could not start";
    var detail = document.createElement("p");
    detail.className = "muted";
    detail.textContent = message;
    var retry = document.createElement("button");
    retry.type = "button";
    retry.textContent = "Reload the reader";
    retry.addEventListener("click", function () { window.location.reload(); });
    wrap.appendChild(heading);
    wrap.appendChild(detail);
    wrap.appendChild(retry);
    main.appendChild(wrap);
  }
  window.addEventListener("error", function (event) {
    var target = event.target;
    if (target && target !== window && target.tagName === "SCRIPT" &&
        /assets\/app\.js(?:\?|$)/.test(target.src || "")) {
      report("The reader's JavaScript file did not load. Check the preview deployment's asset response and try again.");
      return;
    }
    if (event.error) {
      report("A JavaScript error stopped the reader: " +
        (event.message || event.error.message || "Unknown error") +
        (event.lineno ? " (line " + event.lineno + ")" : "") + ".");
    }
  }, true);
  window.addEventListener("unhandledrejection", function (event) {
    var reason = event.reason;
    report("A startup operation failed: " +
      (reason && reason.message ? reason.message : String(reason || "Unknown error")) + ".");
  });
  window.setTimeout(function () {
    if (main.querySelector(".loading")) {
      report("The reader did not finish starting. A required startup request may be stalled or blocked.");
    }
  }, 15000);
})();