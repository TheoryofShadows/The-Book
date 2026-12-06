/* Today's short brief, from /shorts.json.

   The HTML already shows chapter 1, so the page is readable with no script
   and a crawler sees a real quotation. This replaces that with the chapter
   the day calls for, and copies a prompt that points at the rules in the
   JSON rather than restating them. */
(function () {
  "use strict";
  var root = document.getElementById("short-today");
  var button = document.getElementById("copy-brief");
  if (!root || !button) return;

  function dayIndex(n, epoch) {
    var start = Date.parse(epoch + "T00:00:00Z");
    var now = Date.now();
    var days = Math.floor((now - start) / 86400000);
    if (!isFinite(days) || days < 0) days = 0;
    return n ? days % n : 0;
  }

  function promptFor(ch) {
    return [
      "Write a YouTube Short for The Book and Me.",
      "Follow every rule in https://thebookandme.com/shorts.json . Those rules win if anything else conflicts.",
      "",
      "Chapter: " + ch.title + (ch.section ? " · " + ch.section : ""),
      "Context (a scholarly range, not a fact): " + (ch.context || "None given."),
      "Source: " + (ch.source || ""),
      "URL: " + ch.url,
      "",
      "Quotation (this is the script; do not paraphrase):",
      "\u201c" + ch.quotation + "\u201d"
    ].join("\n");
  }

  function show(ch, text) {
    root.innerHTML = "";
    var h = document.createElement("h3");
    h.textContent = ch.title;
    var part = document.createElement("p");
    part.className = "muted";
    part.textContent = ch.section || "";
    var quote = document.createElement("blockquote");
    quote.textContent = ch.quotation;
    var note = document.createElement("p");
    note.className = "muted";
    note.textContent = ch.context || "";
    var linkp = document.createElement("p");
    var a = document.createElement("a");
    a.href = ch.url;
    a.textContent = ch.title;
    linkp.appendChild(a);
    root.appendChild(h);
    root.appendChild(part);
    root.appendChild(quote);
    root.appendChild(note);
    root.appendChild(linkp);
    root._brief = text;
  }

  fetch("../shorts.json").then(function (r) { return r.json(); }).then(function (data) {
    var chapters = data.chapters || [];
    if (!chapters.length) return;
    var ch = chapters[dayIndex(chapters.length, data.epoch || "2026-01-01")];
    show(ch, promptFor(ch));
  }).catch(function () { /* the chapter printed in the HTML stays */ });

  button.addEventListener("click", function () {
    var text = root._brief;
    if (!text) {
      var quote = root.querySelector("blockquote");
      var title = root.querySelector("h3");
      text = promptFor({
        title: title ? title.textContent : "",
        section: "",
        context: "",
        source: "",
        url: "https://thebookandme.com/shorts.json",
        quotation: quote ? quote.textContent : ""
      });
    }
    var done = function () { button.textContent = "Copied"; };
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(done, done);
    else done();
  });
})();
