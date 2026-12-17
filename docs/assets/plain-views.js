/* Progressive enhancement for the plain /timeline/ and /contents/ pages.
   The static HTML stays exactly as built (crawlers and no-JS readers get the
   table and the list). When this script runs it draws the same graph and the
   same switches the reader has, from the same data files, and folds the
   static content into a <details> underneath. Classic script, no libraries. */
(function () {
  "use strict";
  var path = location.pathname.replace(/index\.html$/, "");
  var isTimeline = /\/timeline\/$/.test(path);
  var isContents = /\/contents\/$/.test(path);
  if (!isTimeline && !isContents) return;

  function el(tag, attrs, kids) {
    var n = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      if (k === "text") n.textContent = attrs[k];
      else if (k === "onclick") n.addEventListener("click", attrs[k]);
      else n.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (c) { if (c) n.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
    return n;
  }
  function getJSON(url) {
    return fetch(url, { credentials: "same-origin" }).then(function (r) {
      if (!r.ok) throw new Error(url + " " + r.status);
      return r.json();
    });
  }
  function store(key, val) {
    try {
      if (val === undefined) return localStorage.getItem(key);
      localStorage.setItem(key, val);
    } catch (e) { return null; }
  }
  var SMALL = /^(a|an|and|as|at|but|by|for|in|of|on|or|the|to|with)$/i;
  var SHOUT = /^(i|ii|iii|iv|vi|vii|viii|ix|x|xi|xii)$/i;
  function titleCase(s) {
    return String(s).toLowerCase().replace(/[a-z0-9]+(?:['\u2019][a-z]+)?/gi, function (w, at) {
      if (SHOUT.test(w)) return w.toUpperCase();
      if (at > 0 && SMALL.test(w)) return w;
      return w.charAt(0).toUpperCase() + w.slice(1);
    });
  }
  function fmt(n) { return Number(n).toLocaleString("en-US"); }
  function yearText(y) { return Math.abs(y) + (y < 0 ? " BCE" : " CE"); }
  function spanText(sp) {
    if (!sp) return "no date given";
    var head = sp.approx ? "c. " : "";
    if (sp.open) return sp.open + " " + head + yearText(sp.to);
    if (sp.frm === sp.to) return head + yearText(sp.frm);
    if ((sp.frm < 0) === (sp.to < 0)) return head + Math.abs(sp.frm) + "\u2013" + yearText(sp.to);
    return head + yearText(sp.frm) + " \u2013 " + yearText(sp.to);
  }
  function workHref(id) { return "../read/" + id + "/"; }
  function chapterHref(w, idx) {
    var slugs = w && w.slugs;
    if (slugs && slugs.length > 1 && slugs[idx]) return "../read/" + w.id + "/" + slugs[idx] + "/";
    return workHref(w ? w.id : "");
  }

  function segmented(options, current, label, onPick) {
    var seg = el("div", { class: "seg pv-seg", role: "group", "aria-label": label });
    options.forEach(function (p) {
      seg.appendChild(el("button", {
        type: "button", "data-mode": p[0],
        "aria-pressed": current === p[0] ? "true" : "false",
        text: p[1],
        onclick: function () {
          Array.prototype.forEach.call(seg.children, function (b) {
            b.setAttribute("aria-pressed", b.getAttribute("data-mode") === p[0] ? "true" : "false");
          });
          onPick(p[0], p[1]);
        }
      }));
    });
    return seg;
  }

  function foldStatic(main, keepSelector, summaryText) {
    var wrap = main.querySelector(".wrap-wide, .wrap") || main;
    var kids = Array.prototype.slice.call(wrap.children);
    var d = el("details", { class: "pv-static" });
    d.appendChild(el("summary", { text: summaryText }));
    var started = false;
    kids.forEach(function (k) {
      if (!started) { if (k.matches(keepSelector)) started = true; else return; }
      if (k.matches("p") && k.querySelector('a.chip[href*="#/"]') && !k.querySelector("table")) return;
      d.appendChild(k);
    });
    return { wrap: wrap, details: d };
  }

  /* ------------------------------------------------------------ timeline */

  function timelineRows(manifest, mode) {
    var rows = [];
    manifest.sections.forEach(function (s) {
      s.works.forEach(function (w) {
        var spans = (w.positions && w.positions.span) || {};
        rows.push({
          id: w.id, title: w.title, section: s,
          crit: spans.crit || null, trad: spans.trad || null,
          composite: (w.positions && w.positions.composite) || null
        });
      });
    });
    rows.forEach(function (r) {
      ["crit", "trad"].forEach(function (m) {
        var own = r[m];
        r[m + "Placed"] = own ? "own" : (r.section.span ? "section" : null);
        r[m] = own || r.section.span || null;
      });
    });
    return rows;
  }

  function buildTimeline(manifest) {
    var main = document.getElementById("main");
    if (!main || !main.querySelector("table.grid")) return;
    var folded = foldStatic(main, "table.grid", "The same list as a table, with the dates in words");
    var wrap = folded.wrap;

    var lede = wrap.querySelector("p.lede");
    if (lede) lede.textContent = "Every work in the volume, drawn against time. A bar is a range, not a date: its length is how much the position it comes from actually commits to. Switch between critical dating, traditional dating, or both side by side.";

    var mode = store("plain-timeline-mode") || "crit";
    if (["crit", "trad", "both"].indexOf(mode) < 0) mode = "crit";
    var body = el("div", { class: "pv-body", "aria-live": "polite" });
    var says = el("p", { class: "pv-says" });
    var seg = segmented([["crit", "Critical dating"], ["trad", "Traditional dating"], ["both", "Both side by side"]],
      mode, "Which dating to draw", function (m, label) {
        mode = m; store("plain-timeline-mode", m); render();
      });
    var toolbar = el("div", { class: "toolbar pv-toolbar" }, [
      el("span", { class: "pv-label", text: "Show:" }), seg
    ]);
    var h1 = wrap.querySelector("h1");
    h1.insertAdjacentElement("afterend", toolbar);
    if (lede) toolbar.insertAdjacentElement("afterend", lede);
    lede ? lede.insertAdjacentElement("afterend", says) : toolbar.insertAdjacentElement("afterend", says);
    says.insertAdjacentElement("afterend", body);
    wrap.appendChild(folded.details);
    document.documentElement.classList.add("pv-on");

    function axisFor(lo, hi) {
      var axis = el("div", { class: "tl-axis" });
      var at = function (y) { return ((y - lo) / (hi - lo)) * 100; };
      var step = (hi - lo) > 1600 ? 400 : (hi - lo) > 700 ? 200 : 100;
      /* On a phone the axis is only ~200px wide, so thin the labels until
         neighbours are at least ~62px apart and never collide. */
      var axisPx = Math.max(120, window.innerWidth - (window.innerWidth < 640 ? 175 : 420));
      while (step < (hi - lo) && axisPx * step / (hi - lo) < 62) step *= 2;
      for (var y = Math.ceil(lo / step) * step; y <= hi; y += step) {
        var tick = el("span", { class: "tl-tick", text: y === 0 ? "BCE | CE" : yearText(y) });
        var pct = at(y);
        tick.style.left = pct + "%";
        if (pct < 8) tick.style.transform = "translateX(0)";
        else if (pct > 92) tick.style.transform = "translateX(-100%)";
        axis.appendChild(tick);
      }
      return { axis: axis, at: at };
    }

    function bar(track, sp, at, placed, composite, extra) {
      var b = el("span", { class: "tl-bar " + (sp.kind || "") + (sp.open ? " open-" + sp.open : "") + (composite ? " composite" : "") + (extra ? " " + extra : "") });
      var left = sp.open === "before" ? 0 : at(sp.frm);
      var right = sp.open === "after" ? 100 : at(sp.to);
      b.style.left = left + "%";
      b.style.width = Math.max(0.8, right - left) + "%";
      if (placed === "section") b.classList.add("pv-era");
      track.appendChild(b);
    }

    function legend(both) {
      var l = el("ul", { class: "pv-legend", "aria-label": "Legend" });
      function item(cls, text) { l.appendChild(el("li", {}, [el("span", { class: "pv-swatch " + cls, "aria-hidden": "true" }), text])); }
      if (both) { item("pv-crit", "Critical dating"); item("pv-trad", "Traditional dating"); }
      else item("", "Dated by the work's own position");
      item("pv-era", "Placed by the era it is filed under (looser)");
      item("composite", "Hatched: not one date (a composite book)");
      return l;
    }

    function render() {
      body.innerHTML = "";
      var rows = timelineRows(manifest, mode);
      var both = mode === "both";
      var key = both ? "crit" : mode;
      says.textContent = mode === "crit" ? "Critical dating: when scholars think each work reached its present form. Ordered by when each bar starts."
        : mode === "trad" ? "Traditional dating: the date tradition gives each work or its author. Ordered by when each bar starts."
        : "Both perspectives on one axis, in critical order: critical dating on top, traditional underneath, so you can see where they disagree.";

      var dated = rows.filter(function (r) { return both ? (r.crit || r.trad) : r[key]; });
      var undated = rows.filter(function (r) { return both ? !(r.crit || r.trad) : !r[key]; });
      if (!dated.length) { body.appendChild(el("p", { text: "No work carries a date under this column." })); return; }
      dated.sort(function (a, b) {
        var sa = a[key] || a.trad, sb = b[key] || b.trad;
        return sa.frm - sb.frm || sa.to - sb.to;
      });
      var vals = [];
      dated.forEach(function (r) {
        (both ? [r.crit, r.trad] : [r[key]]).forEach(function (sp) { if (sp) { vals.push(sp.frm, sp.to); } });
      });
      var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
      var pad = Math.round((hi - lo) * 0.03) || 25;
      lo -= pad; hi += pad;
      var ax = axisFor(lo, hi);
      body.appendChild(legend(both));

      var chart = el("div", { class: "pv-chart" + (both ? " pv-both" : "") });
      var head = el("div", { class: "pv-axisrow" }, [el("span", { class: "pv-axisname", text: fmt(dated.length) + " works" }), ax.axis]);
      chart.appendChild(head);
      dated.forEach(function (r) {
        var row = el("a", { class: "tl-row pv-row" + (both ? " pv-row-both" : ""), href: workHref(r.id) });
        row.appendChild(el("span", { class: "tl-name", text: titleCase(r.title) }));
        var track = el("span", { class: "tl-track" + (both ? " pv-track-both" : "") });
        var when = [];
        if (both) {
          var t1 = el("span", { class: "tl-track pv-sub" });
          if (r.crit) bar(t1, r.crit, ax.at, r.critPlaced, r.composite, "pv-crit");
          var t2 = el("span", { class: "tl-track pv-sub" });
          if (r.trad) bar(t2, r.trad, ax.at, r.tradPlaced, r.composite, "pv-trad");
          track.appendChild(t1); track.appendChild(t2);
          when.push("Critical: " + (r.crit ? spanText(r.crit) : "no date"));
          when.push("Traditional: " + (r.trad ? spanText(r.trad) : "no date"));
        } else {
          bar(track, r[key], ax.at, r[key + "Placed"], r.composite, "");
          when.push(spanText(r[key]) + (r.composite ? " \u00b7 not one date" : ""));
        }
        row.appendChild(track);
        var w = el("span", { class: "tl-when" });
        when.forEach(function (t, i) { if (i) w.appendChild(el("br")); w.appendChild(document.createTextNode(t)); });
        row.appendChild(w);
        row.title = titleCase(r.title) + " \u2014 " + when.join("; ");
        chart.appendChild(row);
      });
      body.appendChild(chart);

      var ownKey = both ? "crit" : key;
      var byOwn = dated.filter(function (r) { return r[ownKey + "Placed"] === "own"; }).length;
      var note = el("p", { class: "tl-note" });
      note.appendChild(el("strong", { text: fmt(byOwn) }));
      note.appendChild(document.createTextNode(" of these " + fmt(dated.length) + " are placed by the work's own dated position" + (both ? " (critical)" : "") + ", each with its citation on the work itself. The rest are placed by the era they are filed under, which is a looser claim, and are drawn fainter. "));
      note.appendChild(el("a", { href: "../#/method", text: "How the dating was decided" }));
      note.appendChild(document.createTextNode("."));
      body.appendChild(note);

      if (undated.length) {
        var det = el("details", { class: "tl-undated" });
        det.appendChild(el("summary", { text: fmt(undated.length) + " works carry no date under this " + (both ? "view" : "column") }));
        det.appendChild(el("p", { class: "muted", text: "Nothing here is a gap in the data. Many traditional positions name a person rather than a time, and the later collections \u2014 the Testaments, the Apostolic Fathers, the Shepherd \u2014 are filed after the numbered eras and have no era range to fall back on." }));
        det.appendChild(el("div", { class: "tl-undated-list" }, undated.map(function (r) {
          return el("a", { class: "chip", href: workHref(r.id), text: titleCase(r.title) });
        })));
        body.appendChild(det);
      }
    }
    render();
  }

  /* ------------------------------------------------------------ contents */

  function buildContents(manifest, canon) {
    var main = document.getElementById("main");
    if (!main) return;
    var folded = foldStatic(main, "div.era", "The full contents list, grouped by period");
    var wrap = folded.wrap;
    var byId = {};
    manifest.sections.forEach(function (s) { s.works.forEach(function (w) { byId[w.id] = { w: w, s: s }; }); });

    var lede = wrap.querySelector("p.lede");
    if (lede) lede.textContent = "The same library, sorted three ways. Chronological is the order the books were written. As a story is every chapter in the order the events are told. Canonical is the order a printed Bible would use.";

    var mode = store("plain-contents-mode") || "chrono";
    if (["chrono", "story", "canon"].indexOf(mode) < 0) mode = "chrono";
    var says = el("p", { class: "pv-says" });
    var body = el("div", { class: "pv-body" });
    var seg = segmented([["chrono", "Chronological"], ["story", "As a story"], ["canon", "Canonical"]],
      mode, "Which order to list", function (m) { mode = m; store("plain-contents-mode", m); render(); });
    var toolbar = el("div", { class: "toolbar pv-toolbar" }, [el("span", { class: "pv-label", text: "Order:" }), seg]);
    var h1 = wrap.querySelector("h1");
    h1.insertAdjacentElement("afterend", toolbar);
    if (lede) toolbar.insertAdjacentElement("afterend", lede);
    (lede || toolbar).insertAdjacentElement("afterend", says);
    says.insertAdjacentElement("afterend", body);
    wrap.appendChild(folded.details);
    document.documentElement.classList.add("pv-on");

    function table(heads, cls) {
      var t = el("table", { class: "grid pv-table" + (cls ? " " + cls : "") });
      t.appendChild(el("thead", {}, [el("tr", {}, heads.map(function (h) {
        return el("th", { class: h[1] || null, text: h[0] });
      }))]));
      t.appendChild(el("tbody"));
      return t;
    }
    function td(content, cls) {
      var c = el("td", { class: cls || null });
      (Array.isArray(content) ? content : [content]).forEach(function (x) {
        if (x == null) return;
        c.appendChild(typeof x === "string" ? document.createTextNode(x) : x);
      });
      return c;
    }

    function render() {
      body.innerHTML = "";
      if (mode === "chrono") {
        says.textContent = "Chronological: every work in the order scholars place its writing, grouped by period.";
        manifest.sections.forEach(function (s) {
          if (!s.works.length) return;
          var name = ((s.roman ? s.roman + ". " : "") + titleCase(s.name || s.title || "")) + (s.dates ? " \u00b7 " + s.dates : "");
          body.appendChild(el("h2", { class: "pv-era", text: name }));
          var intro = s.intro;
          (intro ? (typeof intro === "string" ? [intro] : intro) : []).forEach(function (p) {
            if (String(p).trim()) body.appendChild(el("p", { class: "muted", text: p }));
          });
          var t = table([["Work"], ["Chapters", "num"], ["Words", "num"]]);
          var tb = t.querySelector("tbody");
          s.works.forEach(function (w) {
            tb.appendChild(el("tr", {}, [
              td(el("a", { href: workHref(w.id), text: titleCase(w.title) })),
              td(w.chapters ? String(w.chapters) : "\u2014", "num"),
              td(w.words ? fmt(w.words) : "\u2014", "num")
            ]));
          });
          body.appendChild(t);
        });
      } else if (mode === "story") {
        says.textContent = "As a story: every chapter in the order the events are told, from the beginnings onward.";
        body.appendChild(el("p", { class: "loading", text: "Loading the story\u2026" }));
        getJSON("../data/story-order.json").then(function (order) {
          if (mode !== "story") return;
          body.innerHTML = "";
          var labels = {};
          order.eras.forEach(function (era) { labels[era.id] = era.label; });
          var groups = [], last = null;
          order.runs.forEach(function (run) {
            if (!last || last.era !== run.era) { last = { era: run.era, runs: [] }; groups.push(last); }
            last.runs.push(run);
          });
          groups.forEach(function (g) {
            body.appendChild(el("h2", { class: "pv-era", text: labels[g.era] || g.era }));
            var t = table([["Work"], ["Chapters"]]);
            var tb = t.querySelector("tbody");
            g.runs.forEach(function (run) {
              var m = byId[run.work];
              var n = run.to - run.from + 1;
              var label = n === 1 ? (run.n1 != null ? "Chapter " + run.n1 : "1 chapter")
                : (run.n1 != null && run.n2 != null ? "Chapters " + run.n1 + "\u2013" + run.n2 : n + " chapters");
              tb.appendChild(el("tr", {}, [
                td(el("a", { href: m ? chapterHref(m.w, run.from) : workHref(run.work), text: m ? titleCase(m.w.title) : run.work })),
                td(label)
              ]));
            });
            body.appendChild(t);
          });
        }).catch(function () {
          body.innerHTML = "";
          body.appendChild(el("p", { text: "The story order could not be loaded." }));
        });
      } else {
        says.textContent = "Canonical: the books in the order a printed Bible uses, with where each one sits in this library.";
        if (!canon) { body.appendChild(el("p", { text: "The canonical order could not be loaded." })); return; }
        var t = table([["Book"], ["Where it sits here"], ["Read"]]);
        var tb = t.querySelector("tbody");
        var division = null;
        canon.books.forEach(function (b) {
          if (b.division !== division) {
            division = b.division;
            tb.appendChild(el("tr", { class: "pv-div" }, [el("th", { colspan: "3", scope: "colgroup", text: division || "" })]));
          }
          var eras = b.works.map(function (id) { return byId[id] ? (byId[id].s.roman || "\u2014") : null; }).filter(Boolean);
          var links = [];
          if (!b.works.length) links.push(el("span", { class: "muted", text: "not in this volume" }));
          b.works.forEach(function (id, i) {
            if (i) links.push(" \u00b7 ");
            var m = byId[id];
            links.push(el("a", { href: workHref(id), text: m ? titleCase(m.w.title) : id }));
          });
          tb.appendChild(el("tr", {}, [
            td(el("strong", { text: b.name })),
            td(eras.length ? "Section " + eras.join(", ") : "\u2014", "muted"),
            td(links)
          ]));
        });
        body.appendChild(t);
      }
    }
    render();
  }

  function start() {
    if (isTimeline) {
      getJSON("../data/manifest.json").then(buildTimeline).catch(function () { /* static page stays */ });
    } else {
      Promise.all([getJSON("../data/manifest.json"), getJSON("../data/canon.json").catch(function () { return null; })])
        .then(function (r) { buildContents(r[0], r[1]); }).catch(function () { /* static page stays */ });
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
