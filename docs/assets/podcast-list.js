/* The podcast list at /podcast/: every episode in reading order, searchable.
   The page prints the first episodes as plain HTML; this script loads the
   full list from episodes.json and adds search, a book filter and paging. */
(function () {
  "use strict";
  var PAGE = 100;
  var app = document.getElementById("pod-app");
  var q = document.getElementById("pod-q");
  var bookSel = document.getElementById("pod-book");
  var count = document.getElementById("pod-count");
  var more = document.getElementById("pod-more");
  var form = document.getElementById("pod-form");
  if (!app || !q || !bookSel) return;

  var all = [];
  var books = [];      // [{key, name, first}]
  var shown = PAGE;
  var player = null;
  var lastTracked = "";

  function norm(s) {
    return String(s || "").toLowerCase()
      .normalize("NFD").replace(/[\u0300-\u036f]/g, "")
      .replace(/[^a-z0-9]+/g, " ").trim();
  }
  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  // Books the library files in several works; the feed treats each as one.
  var PARTS = {
    "1-enoch-the-book-of-the-watchers-chapters-1-36": "1-enoch",
    "1-enoch-the-book-of-parables-chapters-37-71": "1-enoch",
    "1-enoch-the-astronomical-book-chapters-72-82": "1-enoch",
    "1-enoch-dream-visions-and-the-epistle-of-enoch-chapters-83-108": "1-enoch",
    "isaiah-1-39-first-isaiah": "isaiah",
    "isaiah-40-55-second-isaiah": "isaiah",
    "isaiah-56-66-third-isaiah": "isaiah",
    "zechariah-1-8": "zechariah",
    "zechariah-9-14": "zechariah"
  };
  for (var v = 1; v <= 5; v++) PARTS["vision-" + v] = "shepherd-of-hermas";
  for (var c = 1; c <= 12; c++) PARTS["commandment-" + c] = "shepherd-of-hermas";
  for (var m2 = 1; m2 <= 10; m2++) PARTS["similitude-" + m2] = "shepherd-of-hermas";
  var PART_NAMES = { "1-enoch": "1 Enoch", "isaiah": "Isaiah", "zechariah": "Zechariah", "shepherd-of-hermas": "The Shepherd of Hermas" };

  function bookOf(path) {
    var m = /\/read\/([^\/]+)\//.exec(path);
    var w = m ? m[1] : "";
    return PARTS[w] || w;
  }
  // "Genesis 12" -> "Genesis"; "1 Enoch Chapter 4" -> "1 Enoch";
  // keep "1 Chronicles 1" -> "1 Chronicles" (uppercase Roman numerals only).
  function bookName(title) {
    return title
      .replace(/\s+(?:Chapter|Section|Paragraph|Fragment)\s+[0-9IVXLC]+.*$/i, "")
      .replace(/\s+(?:[0-9]+|[IVXLC]+(?:\b|$)).*$/, "")
      .replace(/\s+(Prologue|The whole|I\. opening)$/i, "").trim() || title;
  }

  function matches(ep, terms, book) {
    if (book && ep.book !== book) return false;
    for (var i = 0; i < terms.length; i++) {
      var t = terms[i];
      // A number must be a whole word, so "genesis 3" does not also find
      // Genesis 30. Words match from their start, so "psal" finds Psalms.
      if (/^[0-9]+$/.test(t)) {
        if (ep.words.indexOf(t) === -1) return false;
      } else if (ep.hay.indexOf(t) === -1 &&
                 !ep.words.some(function (w) { return w.indexOf(t) === 0; })) {
        return false;
      } else if (!ep.words.some(function (w) { return w.indexOf(t) === 0; })) {
        return false;
      }
    }
    return true;
  }

  function render() {
    var terms = norm(q.value).split(" ").filter(Boolean);
    var book = bookSel.value;
    var hits = [];
    for (var i = 0; i < all.length; i++) {
      if (matches(all[i], terms, book)) hits.push(all[i]);
    }
    var n = Math.min(shown, hits.length);
    var html = '<ol class="pod-list" id="pod-list">';
    for (var j = 0; j < n; j++) {
      var ep = hits[j];
      html += '<li value="' + ep.n + '"><a class="pod-title" href="' + esc(ep.path) + '">' +
        esc(ep.title) + '</a> <a class="pod-audio" href="' + esc(ep.audio) +
        '" type="audio/mp4" data-title="' + esc(ep.title) + '">Listen</a>';
      if (terms.length && ep.excerpt) {
        html += '<p class="pod-snip">' + esc(ep.excerpt) + "</p>";
      }
      html += "</li>";
    }
    html += "</ol>";
    if (!hits.length) html = '<p class="pod-none">No episodes match. Try a book name, like Genesis or Job.</p>';
    app.innerHTML = html;
    var total = all.length.toLocaleString();
    if (terms.length || book) {
      count.textContent = hits.length.toLocaleString() + " of " + total +
        " episodes match" + (n < hits.length ? "; showing " + n : "") + ".";
    } else {
      count.textContent = "Showing " + n.toLocaleString() + " of " + total + " episodes, in order from Genesis 1.";
    }
    more.hidden = n >= hits.length;
  }

  function play(a) {
    if (!player) {
      player = document.createElement("div");
      player.className = "pod-player";
      player.innerHTML = '<p class="count" id="pod-now"></p><audio controls preload="none"></audio>';
      app.parentNode.insertBefore(player, app);
    }
    var audio = player.querySelector("audio");
    var title = a.getAttribute("data-title") || "";
    document.getElementById("pod-now").textContent = "Playing: " + title;
    if (navigator.sendBeacon && lastTracked !== a.href) {
      lastTracked = a.href;
      var li = a.closest ? a.closest("li") : null;
      var link = li && li.querySelector("a.pod-title");
      var bk = link ? bookOf(link.getAttribute("href") || "") : "episode";
      var psrc = ("play-" + (bk || "episode"))
        .toLowerCase().replace(/[^a-z0-9-]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60);
      try {
        navigator.sendBeacon("/api/event", JSON.stringify({ e: "podcast_click", s: psrc }));
      } catch (_) {}
    }
    audio.src = a.href;
    var p = audio.play();
    if (p && p.catch) p.catch(function () {});
    player.scrollIntoView({ block: "nearest" });
  }

  app.addEventListener("click", function (ev) {
    var a = ev.target.closest ? ev.target.closest("a.pod-audio") : null;
    if (!a || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.button) return;
    ev.preventDefault();
    play(a);
  });

  var timer = null;
  function changed() {
    shown = PAGE;
    clearTimeout(timer);
    timer = setTimeout(render, 80);
  }
  q.addEventListener("input", changed);
  bookSel.addEventListener("change", function () { shown = PAGE; render(); });
  if (form) form.addEventListener("submit", function (ev) { ev.preventDefault(); shown = PAGE; render(); });
  more.addEventListener("click", function () { shown += PAGE; render(); });

  fetch("episodes.json").then(function (r) {
    if (!r.ok) throw new Error("episodes " + r.status);
    return r.json();
  }).then(function (data) {
    var seen = {};
    all = (data.episodes || []).map(function (r) {
      var book = bookOf(r[2]);
      var ep = { n: r[0], title: r[1], path: ".." + r[2], audio: r[3], excerpt: r[4] || "", book: book };
      if (!seen[book]) {
        seen[book] = { key: book, name: PART_NAMES[book] || bookName(r[1]), n: 0 };
        books.push(seen[book]);
      }
      seen[book].n++;
      ep.hay = norm(r[1] + " " + book.replace(/-/g, " ") + " " + seen[book].name + " " + ep.excerpt);
      ep.words = ep.hay.split(" ");
      return ep;
    });
    books.sort(function (a, b) { return a.name.localeCompare(b.name); });
    var opts = '<option value="">All books</option>';
    books.forEach(function (b) {
      opts += '<option value="' + esc(b.key) + '">' + esc(b.name) + " (" + b.n + ")</option>";
    });
    bookSel.innerHTML = opts;
    try {
      var params = new URLSearchParams(location.search);
      if (params.get("q")) q.value = params.get("q");
      if (params.get("book") && seen[params.get("book")]) bookSel.value = params.get("book");
    } catch (e) {}
    render();
  }).catch(function () {
    count.textContent = "The full list did not load. The first episodes are below, and the podcast feed has them all.";
  });
})();
