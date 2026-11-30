/* /support/go/<choice>/: a one-step hop to the Stripe Payment Link, so that
   cookie-less Cloudflare Web Analytics can count which option was chosen as an
   ordinary page view. replace() keeps this page out of history, so the back
   button on Stripe's checkout returns to /support/, not here. Only a
   buy.stripe.com address is ever followed. */
(function () {
  var a = document.getElementById("go");
  if (!a || !/^https:\/\/buy\.stripe\.com\//.test(a.href)) return;
  setTimeout(function () { location.replace(a.href); }, 400);
})();
