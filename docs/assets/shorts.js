/* Today's short, and the seven days through Saturday, from /shorts.json.

   The HTML already shows chapter 1, so the page is readable with no script.
   This replaces that with the chapter the day calls for, and copies a post
   for each place the same quotation goes. The quotation is not rewritten.
   The YouTube button copies a prompt that points at the rules in the JSON
   rather than restating them. */
(function () {
  "use strict";
  var root = document.getElementById("short-today");
  var row = document.getElementById("copy-row");
  var week = document.getElementById("short-week");
  if (!root || !row) return;

  var LABELS = {
    youtube: "Copy the YouTube brief",
    tiktok: "Copy the TikTok post",
    x: "Copy the X post",
    pinterest: "Copy the Pinterest pin",
    kick: "Copy the Kick line"
  };

  function dayIndex(n, epoch) {
    var start = Date.parse(epoch + "T00:00:00Z");
    var days = Math.floor((Date.now() - start) / 86400000);
    if (!isFinite(days) || days < 0) days = 0;
    return n ? days % n : 0;
  }

  function utcDay(epoch, daysFromEpoch) {
    var t = Date.parse(epoch + "T00:00:00Z") + daysFromEpoch * 86400000;
    return new Date(t).toISOString().slice(0, 10);
  }

  function clip(text, room) {
    if (text.length <= room) return text;
    var cut = text.slice(0, room);
    var sentence = Math.max(cut.lastIndexOf(". "), cut.lastIndexOf(".\n"));
    if (sentence > 40) return cut.slice(0, sentence + 1);
    var space = cut.lastIndexOf(" ");
    if (space > 20) return cut.slice(0, space);
    return cut;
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

  function postsFor(ch) {
    var quote = ch.quotation || "";
    var url = ch.url || "";
    var title = ch.title || "";
    var xHead = title + "\n\n\u201c";
    var xTail = "\u201d\n\n" + url;
    var x = xHead + clip(quote, Math.max(20, 280 - xHead.length - xTail.length)) + xTail;
    var pinTail = "\n\n" + url;
    var pin = title + "\n\n" + clip(quote, Math.max(40, 500 - title.length - pinTail.length - 2)) + pinTail;
    return {
      youtube: promptFor(ch),
      tiktok: title + "\n\n\u201c" + quote + "\u201d\n\nRead along. The voice is synthetic, not a person.\n" + url,
      x: x,
      pinterest: pin,
      kick: "Reading " + title + ". The voice is synthetic, not a person.\n" + url
    };
  }

  function copyButton(channel, text) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "chip";
    b.textContent = LABELS[channel] || channel;
    b.addEventListener("click", function () {
      var done = function () { b.textContent = "Copied"; };
      if (navigator.clipboard && text) navigator.clipboard.writeText(text).then(done, done);
      else done();
    });
    return b;
  }

  function fillRow(node, posts) {
    node.innerHTML = "";
    ["youtube", "tiktok", "x", "pinterest", "kick"].forEach(function (channel) {
      node.appendChild(copyButton(channel, posts[channel]));
    });
  }

  function show(ch) {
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
    fillRow(row, postsFor(ch));
  }

  function showWeek(chapters, start, epoch, n) {
    if (!week) return;
    week.innerHTML = "";
    var days = Math.floor((Date.now() - Date.parse(epoch + "T00:00:00Z")) / 86400000);
    if (!isFinite(days) || days < 0) days = 0;
    for (var i = 0; i < 7; i++) {
      var ch = chapters[(start + i) % n];
      var li = document.createElement("li");
      var h = document.createElement("h3");
      h.textContent = utcDay(epoch, days + i) + " \u00b7 " + ch.title;
      var quote = document.createElement("blockquote");
      quote.textContent = ch.quotation;
      var buttons = document.createElement("p");
      buttons.className = "copy-row";
      li.appendChild(h);
      li.appendChild(quote);
      li.appendChild(buttons);
      fillRow(buttons, postsFor(ch));
      week.appendChild(li);
    }
  }

  fetch("../shorts.json").then(function (r) { return r.json(); }).then(function (data) {
    var chapters = data.chapters || [];
    if (!chapters.length) return;
    var epoch = data.epoch || "2026-01-01";
    var at = dayIndex(chapters.length, epoch);
    show(chapters[at]);
    showWeek(chapters, at, epoch, chapters.length);
  }).catch(function () {
    var quote = root.querySelector("blockquote");
    var title = root.querySelector("h3");
    fillRow(row, postsFor({
      title: title ? title.textContent : "",
      section: "",
      context: "",
      source: "",
      url: "https://thebookandme.com/shorts.json",
      quotation: quote ? quote.textContent : ""
    }));
  });
})();
