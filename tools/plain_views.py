"""Static graphs and switches for the plain /timeline/ and /contents/ pages.

These are written into the HTML at build time, with no script: the crawlable
pages are tested with every script blocked, and a blocked script is itself a
console error there. The switches are radio buttons styled as a segmented
control, and CSS shows the panel for the checked one, so they work for
everyone, with or without JavaScript.
"""
import html
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "docs", "data")


def _e(s):
    return html.escape(str(s), quote=True)


def _year(y):
    return "%d %s" % (abs(y), "BCE" if y < 0 else "CE")


def span_text(sp):
    """The reader's spanText(), which tools/dates.py describe() matches."""
    if not sp:
        return "no date given"
    head = "c. " if sp.get("approx") else ""
    if sp.get("open"):
        return sp["open"] + " " + head + _year(sp["to"])
    if sp["frm"] == sp["to"]:
        return head + _year(sp["frm"])
    if (sp["frm"] < 0) == (sp["to"] < 0):
        return "%s%d\u2013%s" % (head, abs(sp["frm"]), _year(sp["to"]))
    return "%s%s \u2013 %s" % (head, _year(sp["frm"]), _year(sp["to"]))


def _switch(group, options, label_text, aria):
    # The radios are direct children of the .pv wrapper, ahead of the panels,
    # so the checked one can show its panel with a sibling selector. They are
    # placed over their labels by CSS.
    out = []
    for i, (key, long_, short) in enumerate(options):
        rid = "pv-%s-%s" % (group, key)
        out.append('<input class="pv-radio" type="radio" name="pv-%s" id="%s"%s>'
                   % (group, rid, " checked" if i == 0 else ""))
    out.append('<div class="toolbar pv-toolbar"><span class="pv-label">%s</span>'
               '<div class="seg pv-seg" role="radiogroup" aria-label="%s">' % (_e(label_text), _e(aria)))
    for key, long_, short in options:
        rid = "pv-%s-%s" % (group, key)
        out.append('<label class="pv-opt" for="%s"><span class="pv-long">%s</span>'
                   '<span class="pv-short">%s</span></label>' % (rid, _e(long_), _e(short)))
    out.append("</div></div>")
    return "".join(out)


def _timeline_rows(manifest):
    rows = []
    for s in manifest["sections"]:
        for w in s["works"]:
            spans = ((w.get("positions") or {}).get("span")) or {}
            r = {"id": w["id"], "title": w["title"], "section": s,
                 "composite": (w.get("positions") or {}).get("composite")}
            for m in ("crit", "trad"):
                own = spans.get(m)
                r[m + "_placed"] = "own" if own else ("section" if s.get("span") else None)
                r[m] = own or s.get("span")
            rows.append(r)
    return rows


def _axis(lo, hi):
    step = 400 if hi - lo > 1600 else (200 if hi - lo > 700 else 100)
    ticks = []
    y = math.ceil(lo / step) * step
    while y <= hi:
        pct = (y - lo) / (hi - lo) * 100
        style = "left:%.2f%%" % pct
        if pct < 8:
            style += ";transform:translateX(0)"
        elif pct > 92:
            style += ";transform:translateX(-100%)"
        # Every other tick is marked minor and hidden on phones, where the
        # axis is only about 200px wide and the labels would collide.
        minor = step < 800 and (y // step) % 2 != 0
        ticks.append('<span class="tl-tick%s" style="%s">%s</span>'
                     % (" pv-minor" if minor else "", style, "BCE | CE" if y == 0 else _year(y)))
        y += step
    return '<div class="tl-axis">%s</div>' % "".join(ticks)


def _bar(sp, at, placed, composite, extra=""):
    left = 0 if sp.get("open") == "before" else at(sp["frm"])
    right = 100 if sp.get("open") == "after" else at(sp["to"])
    cls = "tl-bar %s%s%s%s%s" % (
        sp.get("kind") or "",
        (" open-" + sp["open"]) if sp.get("open") else "",
        " composite" if composite else "",
        " pv-era" if placed == "section" else "",
        (" " + extra) if extra else "")
    return ('<span class="%s" style="left:%.2f%%;width:%.2f%%"></span>'
            % (cls.strip(), left, max(0.8, right - left)))


def _legend(both, title_unused=None):
    def item(cls, text):
        return '<li><span class="pv-swatch %s" aria-hidden="true"></span>%s</li>' % (cls, _e(text))
    items = ([item("pv-crit", "Critical dating"), item("pv-trad", "Traditional dating")]
             if both else [item("", "Dated by the work's own position")])
    items.append(item("pv-era", "Placed by the era it is filed under (looser)"))
    items.append(item("composite", "Hatched: these bars are not one date (a composite book)"))
    return '<ul class="pv-legend" aria-label="Legend">%s</ul>' % "".join(items)


def _chart(rows, mode, title_case):
    both = mode == "both"
    key = "crit" if both else mode
    dated = [r for r in rows if (r["crit"] or r["trad"])] if both else [r for r in rows if r[key]]
    undated = [r for r in rows if not (r["crit"] or r["trad"])] if both else [r for r in rows if not r[key]]
    dated.sort(key=lambda r: ((r[key] or r["trad"])["frm"], (r[key] or r["trad"])["to"]))
    vals = []
    for r in dated:
        for sp in ([r["crit"], r["trad"]] if both else [r[key]]):
            if sp:
                vals += [sp["frm"], sp["to"]]
    lo, hi = min(vals), max(vals)
    pad = round((hi - lo) * 0.03) or 25
    lo -= pad
    hi += pad
    at = lambda y: (y - lo) / (hi - lo) * 100

    out = [_legend(both), '<div class="pv-chart%s">' % (" pv-both" if both else "")]
    out.append('<div class="pv-axisrow"><span class="pv-axisname">{:,} works</span>{}</div>'
               .format(len(dated), _axis(lo, hi)))
    for r in dated:
        name = _e(title_case(r["title"]))
        if both:
            t1 = '<span class="tl-track pv-sub">%s</span>' % (
                _bar(r["crit"], at, r["crit_placed"], r["composite"], "pv-crit") if r["crit"] else "")
            t2 = '<span class="tl-track pv-sub">%s</span>' % (
                _bar(r["trad"], at, r["trad_placed"], r["composite"], "pv-trad") if r["trad"] else "")
            track = '<span class="tl-track pv-track-both">%s%s</span>' % (t1, t2)
            when = ["Critical: " + (span_text(r["crit"]) if r["crit"] else "no date"),
                    "Traditional: " + (span_text(r["trad"]) if r["trad"] else "no date")]
        else:
            track = '<span class="tl-track">%s</span>' % _bar(r[key], at, r[key + "_placed"], r["composite"])
            when = [span_text(r[key]) + (" \u00b7 not one date" if r["composite"] else "")]
        out.append('<a class="tl-row pv-row%s placed-%s" href="../read/%s/" title="%s">'
                   '<span class="tl-name">%s</span>%s<span class="tl-when">%s</span></a>'
                   % (" pv-row-both" if both else "", r[key + "_placed"] or "", _e(r["id"]),
                      _e(title_case(r["title"]) + " \u2014 " + "; ".join(when)),
                      name, track, "<br>".join(_e(w) for w in when)))
    out.append("</div>")

    own_key = "crit" if both else key
    by_own = sum(1 for r in dated if r[own_key + "_placed"] == "own")
    out.append('<p class="tl-note"><strong>{:,}</strong> of these {:,} are placed by the '
               "work's own dated position{}, each with its citation on the work itself. "
               "The rest are placed by the era they are filed under, which is a looser "
               'claim, and are drawn fainter. <a href="../#/method">How the dating was '
               "decided</a>.</p>".format(by_own, len(dated), " (critical)" if both else ""))
    if undated:
        out.append('<details class="tl-undated"><summary>{:,} works carry no date under this {}</summary>'
                   '<p class="muted">Nothing here is a gap in the data. Many traditional positions '
                   "name a person rather than a time, and the later collections \u2014 the "
                   "Testaments, the Apostolic Fathers, the Shepherd \u2014 are filed after the "
                   "numbered eras and have no era range to fall back on.</p>"
                   '<div class="tl-undated-list">{}</div></details>'.format(
                       len(undated), "view" if both else "column",
                       "".join('<a class="chip" href="../read/%s/">%s</a>'
                               % (_e(r["id"]), _e(title_case(r["title"]))) for r in undated)))
    return "\n".join(out)


def timeline_views(manifest, title_case):
    rows = _timeline_rows(manifest)
    says = {
        "crit": "Critical dating: when scholars think each work reached its present form. Ordered by when each bar starts.",
        "trad": "Traditional dating: the date tradition gives each work or its author. Ordered by when each bar starts.",
        "both": "Both perspectives on one axis, in critical order: critical dating on top, traditional underneath, so you can see where they disagree.",
    }
    out = ['<div class="pv pv-tl">',
           _switch("tl", [("crit", "Critical dating", "Critical"),
                          ("trad", "Traditional dating", "Traditional"),
                          ("both", "Both side by side", "Both")],
                   "Show:", "Which dating to draw")]
    for m in ("crit", "trad", "both"):
        out.append('<div class="pv-panel pv-panel-%s"><p class="pv-says">%s</p>%s</div>'
                   % (m, _e(says[m]), _chart(rows, m, title_case)))
    out.append("</div>")
    return "\n".join(out)


def _load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as fh:
        return json.load(fh)


def contents_views(manifest, title_case):
    by_id = {}
    for s in manifest["sections"]:
        for w in s["works"]:
            by_id[w["id"]] = (w, s)

    def table(heads, rows_html):
        th = "".join("<th%s>%s</th>" % (' class="num"' if n else "", _e(h)) for h, n in heads)
        return ('<table class="grid pv-table"><thead><tr>%s</tr></thead><tbody>%s</tbody></table>'
                % (th, rows_html))

    # Chronological
    chrono = []
    for s in manifest["sections"]:
        if not s["works"]:
            continue
        name = ((s["roman"] + ". ") if s.get("roman") else "") + title_case(s.get("name") or s.get("title") or "")
        if s.get("dates"):
            name += " \u00b7 " + s["dates"]
        chrono.append('<h2 class="pv-era">%s</h2>' % _e(name))
        intro = s.get("intro")
        for para in ([intro] if isinstance(intro, str) else (intro or [])):
            if str(para).strip():
                chrono.append('<p class="muted">%s</p>' % _e(para))
        trs = []
        for w in s["works"]:
            trs.append('<tr><td><a href="../read/%s/">%s</a></td><td class="num">%s</td><td class="num">%s</td></tr>'
                       % (_e(w["id"]), _e(title_case(w["title"])),
                          w["chapters"] if w.get("chapters") else "\u2014",
                          "{:,}".format(w["words"]) if w.get("words") else "\u2014"))
        chrono.append(table([("Work", False), ("Chapters", True), ("Words", True)], "".join(trs)))

    # As a story
    story = []
    order = _load("story-order.json")
    labels = {era["id"]: era["label"] for era in order["eras"]}
    groups = []
    for run in order["runs"]:
        if not groups or groups[-1][0] != run["era"]:
            groups.append((run["era"], []))
        groups[-1][1].append(run)
    for era, runs in groups:
        story.append('<h2 class="pv-era">%s</h2>' % _e(labels.get(era, era)))
        trs = []
        for run in runs:
            meta = by_id.get(run["work"])
            w = meta[0] if meta else None
            slugs = (w or {}).get("slugs") or []
            href = "../read/%s/" % run["work"]
            if len(slugs) > 1 and run["from"] < len(slugs):
                href = "../read/%s/%s/" % (run["work"], slugs[run["from"]])
            n = run["to"] - run["from"] + 1
            if n == 1:
                label = "Chapter %s" % run["n1"] if run.get("n1") is not None else "1 chapter"
            elif run.get("n1") is not None and run.get("n2") is not None:
                label = "Chapters %s\u2013%s" % (run["n1"], run["n2"])
            else:
                label = "%d chapters" % n
            trs.append('<tr><td><a href="%s">%s</a></td><td>%s</td></tr>'
                       % (_e(href), _e(title_case(w["title"]) if w else run["work"]), _e(label)))
        story.append(table([("Work", False), ("Chapters", False)], "".join(trs)))

    # Canonical
    canon = _load("canon.json")
    trs, division = [], None
    for b in canon["books"]:
        if b.get("division") != division:
            division = b.get("division")
            trs.append('<tr class="pv-div"><th colspan="3" scope="colgroup">%s</th></tr>' % _e(division or ""))
        eras = [by_id[i][1].get("roman") or "\u2014" for i in b["works"] if i in by_id]
        if not b["works"]:
            links = '<span class="muted">not in this volume</span>'
        else:
            links = " \u00b7 ".join('<a href="../read/%s/">%s</a>'
                                    % (_e(i), _e(title_case(by_id[i][0]["title"]) if i in by_id else i))
                                    for i in b["works"])
        trs.append('<tr><td><strong>%s</strong></td><td class="muted">%s</td><td>%s</td></tr>'
                   % (_e(b["name"]), _e("Section " + ", ".join(eras)) if eras else "\u2014", links))
    canonical = table([("Book", False), ("Where it sits here", False), ("Read", False)], "".join(trs))

    says = {
        "chrono": "Chronological: every work in the order scholars place its writing, grouped by period.",
        "story": "As a story: every chapter in the order the events are told, from the beginnings onward.",
        "canon": "Canonical: the books in the order a printed Bible uses, with where each one sits in this library.",
    }
    out = ['<div class="pv pv-ct">',
           _switch("ct", [("chrono", "Chronological", "Chronological"),
                          ("story", "As a story", "As a story"),
                          ("canon", "Canonical", "Canonical")],
                   "Order:", "Which order to list"),
           '<div class="pv-panel pv-panel-chrono"><p class="pv-says">%s</p>%s</div>' % (_e(says["chrono"]), "\n".join(chrono)),
           '<div class="pv-panel pv-panel-story"><p class="pv-says">%s</p>%s</div>' % (_e(says["story"]), "\n".join(story)),
           '<div class="pv-panel pv-panel-canon"><p class="pv-says">%s</p>%s</div>' % (_e(says["canon"]), canonical),
           "</div>"]
    return "\n".join(out)
