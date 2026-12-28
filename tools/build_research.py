#!/usr/bin/env python3
"""Build The Book and Me's source-first ancient-world research register.

The source registry lives in source/research/records.json. This script creates
a static, crawlable Discover page and a public JSON copy. It is deliberately
not a translation engine and does not label collection-level leads as
untranslated artifacts.
"""
from __future__ import annotations

import html
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source" / "research" / "records.json"
BASE = "https://thebookandme.com"
NS = "http://www.sitemaps.org/schemas/sitemap/0.9"


def load_and_validate(path: Path = SOURCE) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1 or not isinstance(data.get("records"), list):
        raise ValueError("research registry must have schema_version 1 and a records list")
    seen = set()
    required = ("id", "title", "kind", "institution", "catalogue_url",
                "lead", "opportunity", "translation_status", "research_status",
                "rights_note", "source_checked")
    for record in data["records"]:
        missing = [key for key in required if not record.get(key)]
        if missing:
            raise ValueError("%s: missing %s" % (record.get("id", "<unknown>"), ", ".join(missing)))
        rid = record["id"]
        if rid in seen:
            raise ValueError("duplicate research record id: " + rid)
        seen.add(rid)
        for key in ("catalogue_url", "institution_url", "project_url"):
            url = record.get(key, "")
            if url and not url.startswith("https://"):
                raise ValueError("%s: %s must use HTTPS" % (rid, key))
        if record.get("translation_status", "").lower() in ("untranslated", "never translated"):
            raise ValueError("%s: do not assert translation status without item-level audit" % rid)
        if not record.get("next_steps"):
            raise ValueError(rid + ": next_steps must be explicit")
    return data


def load_audits(path: Path = ROOT / "source" / "research" / "artifact-audits.json") -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1 or not isinstance(data.get("targets"), list):
        raise ValueError("artifact audit register must have schema_version 1 and a targets list")
    seen = set()
    required = ("id", "title", "identifier", "institution", "catalogue_url",
                "status", "text_status", "translation_status", "rights",
                "novelty", "reviewed")
    for target in data["targets"]:
        missing = [key for key in required if not target.get(key)]
        if missing:
            raise ValueError("%s: missing %s" % (target.get("id", "<unknown>"), ", ".join(missing)))
        if target["id"] in seen:
            raise ValueError("duplicate artifact audit id: " + target["id"])
        seen.add(target["id"])
        for key in ("catalogue_url", "external_catalogue"):
            url = target.get(key, "")
            if url and not url.startswith("https://"):
                raise ValueError("%s: %s must use HTTPS" % (target["id"], key))
        if not target.get("questions"):
            raise ValueError(target["id"] + ": audit questions must be explicit")
        if target.get("novelty", "").lower() in ("new discovery", "untranslated"):
            raise ValueError(target["id"] + ": novelty requires a completed item-level review")
    return data


def load_graph(path: Path = ROOT / "source" / "research" / "relationships.json") -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1:
        raise ValueError("research graph must have schema_version 1")
    node_ids = [node.get("id") for node in data.get("nodes", [])]
    if len(node_ids) != len(set(node_ids)):
        raise ValueError("duplicate research graph node id")
    known = set(node_ids)
    for edge in data.get("edges", []):
        if edge.get("from") not in known or edge.get("to") not in known:
            raise ValueError("research graph edge references an unknown node")
        if not edge.get("type") or not edge.get("claim") or not edge.get("source", "").startswith("https://"):
            raise ValueError("research graph edges need a type, claim, and HTTPS source")
    return data


def load_dossiers(directory: Path = ROOT / "source" / "research" / "dossiers") -> list[dict]:
    dossiers = []
    seen = set()
    for path in sorted(directory.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        required = ("id", "title", "status", "novelty_status", "artifact",
                    "source_record", "textual_audit", "rights", "research_questions",
                    "audit_trail", "sources_checked")
        missing = [key for key in required if not data.get(key)]
        if missing:
            raise ValueError("%s: missing dossier fields: %s" % (path.name, ", ".join(missing)))
        if data["id"] in seen:
            raise ValueError("duplicate dossier id: " + data["id"])
        seen.add(data["id"])
        for url in data["sources_checked"]:
            if not url.startswith("https://"):
                raise ValueError("%s: dossier sources must use HTTPS" % data["id"])
        if data["novelty_status"].lower().startswith("new discovery") and not any(
                "specialist" in str(entry).lower() for entry in data["audit_trail"]):
            raise ValueError("%s: novelty claim requires specialist review trail" % data["id"])
        dossiers.append(data)
    return dossiers


def load_concordances(directory: Path = ROOT / "source" / "research" / "concordances") -> list[dict]:
    records = []
    seen = set()
    for path in sorted(directory.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        required = ("schema_version", "id", "title", "artifact", "composition_witnesses",
                    "edition_status", "sources", "status")
        missing = [key for key in required if not data.get(key)]
        if missing:
            raise ValueError("%s: missing concordance fields: %s" % (path.name, ", ".join(missing)))
        if data["schema_version"] != 1 or data["id"] in seen:
            raise ValueError("%s: invalid schema or duplicate concordance id" % path.name)
        seen.add(data["id"])
        if not data["composition_witnesses"]:
            raise ValueError("%s: concordance needs at least one composition witness" % path.name)
        for witness in data["composition_witnesses"]:
            if not all(witness.get(key) is not None for key in
                       ("composition", "tablet_location", "witness_reading_status", "evidence", "open_tasks")):
                raise ValueError("%s: incomplete witness record" % data["id"])
            if not witness["evidence"]:
                raise ValueError("%s: each witness needs cited evidence" % data["id"])
            for item in witness["evidence"]:
                if not item.get("claim") or not item.get("source", "").startswith("https://"):
                    raise ValueError("%s: witness evidence needs a claim and HTTPS source" % data["id"])
        if not all(url.startswith("https://") for url in data["sources"]):
            raise ValueError("%s: concordance sources must use HTTPS" % data["id"])
        records.append(data)
    return records


def load_agenda(path: Path = ROOT / "source" / "research" / "agenda.json") -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1 or not isinstance(data.get("projects"), list):
        raise ValueError("research agenda must have schema_version 1 and a projects list")
    seen = set()
    for project in data["projects"]:
        if not all(project.get(key) for key in ("id", "title", "question", "method", "deliverable", "guardrails", "sources")):
            raise ValueError("research agenda project is missing required fields")
        if project["id"] in seen:
            raise ValueError("duplicate research agenda id: " + project["id"])
        seen.add(project["id"])
        if not all(url.startswith("https://") for url in project["sources"]):
            raise ValueError("%s: agenda sources must use HTTPS" % project["id"])
    return data


def e(value) -> str:
    return html.escape(str(value or ""), quote=True)


def render(data: dict, audits: dict | None = None, agenda: dict | None = None, concordances: list[dict] | None = None, graph: dict | None = None) -> str:
    audits = audits or {"targets": []}
    agenda = agenda or {"projects": []}
    concordances = concordances or []
    graph = graph or {"nodes": [], "case_studies": []}
    cards = []
    for i, r in enumerate(data["records"], 1):
        languages = ", ".join(r.get("languages", []))
        materials = ", ".join(r.get("materials", []))
        steps = "".join("<li>%s</li>" % e(s) for s in r["next_steps"])
        cards.append(f"""
<article class="research-card" id="{e(r['id'])}" data-search="{e(' '.join([r['title'], r['kind'], r['institution'], languages, materials, r['lead'], r['opportunity']]).lower())}">
  <div class="card-topline"><span>RESEARCH LEAD {i:02d}</span><span class="status">{e(r['research_status'])}</span></div>
  <h2>{e(r['title'])}</h2>
  <p class="card-kind">{e(r['kind'])} · {e(r['period'])}</p>
  <p class="scale">{e(r['scale'])}</p>
  <h3>Why it matters</h3><p>{e(r['lead'])}</p>
  <h3>What we investigate</h3><p>{e(r['opportunity'])}</p>
  <h3>Connection to the library</h3><p>{e(r['connection'])}</p>
  <details><summary>Research plan and source conditions</summary>
    <ul>{steps}</ul>
    <p><strong>Languages:</strong> {e(languages or "Not specified")}</p>
    <p><strong>Materials:</strong> {e(materials or "Not specified")}</p>
    <p><strong>Translation status:</strong> {e(r['translation_status'])}</p>
    <p><strong>Rights:</strong> {e(r['rights_note'])}</p>
    <p><strong>Evidence class:</strong> {e(r['evidence_class'])}</p>
    <p><strong>Checked:</strong> {e(r['source_checked'])}</p>
  </details>
  <div class="source-links"><a href="{e(r['catalogue_url'])}" rel="noopener noreferrer" target="_blank">Open catalogue</a>
    · <a href="{e(r['institution_url'])}" rel="noopener noreferrer" target="_blank">Institution</a>
    · <a href="{e(r['project_url'])}" rel="noopener noreferrer" target="_blank">Project / documentation</a></div>
</article>""")
    policy = "".join("<li>%s</li>" % e(x) for x in data["editorial_policy"])
    audit_cards = []
    for target in audits.get("targets", []):
        links = " · ".join('<a href="%s" rel="noopener noreferrer" target="_blank">%s</a>' %
                           (e(target[key]), label)
                           for key, label in (("catalogue_url", "Catalogue"), ("external_catalogue", "Related catalogue"), ("dossier_url", "Open research dossier"))
                           if target.get(key))
        questions = "".join("<li>%s</li>" % e(q) for q in target.get("questions", []))
        library = " · ".join('<a href="/read/' + e(slug) + '/">' + e(slug.replace("-", " ")) + '</a>'
                             for slug in target.get("library_links", []))
        audit_cards.append(f"""
<article class="artifact-card" id="audit-{e(target['id'])}">
  <div class="card-topline"><span>ARTIFACT AUDIT</span><span class="status">{e(target['status'])}</span></div>
  <h3>{e(target['title'])}</h3>
  <p class="card-kind"><strong>Identifier:</strong> {e(target['identifier'])} · {e(target['date'])}</p>
  <p><strong>Holding institution:</strong> {e(target['institution'])}</p>
  <p><strong>Text evidence:</strong> {e(target['text_status'])}</p>
  <p><strong>Translation:</strong> {e(target['translation_status'])}</p>
  <details><summary>Open audit questions, library links and rights</summary>
    <ul>{questions}</ul>
    <p><strong>Material / language:</strong> {e(target['material'])} · {e(target['language'])}</p>
    <p><strong>Existing library connection:</strong> {library or "Not yet mapped"}</p>
    <p><strong>Rights:</strong> {e(target['rights'])}</p>
    <p><strong>Novelty:</strong> {e(target['novelty'])}</p>
    <p><strong>Reviewed:</strong> {e(target['reviewed'])}</p>
  </details>
  <div class="source-links">{links}</div>
</article>""")
    agenda_cards = []
    for project in agenda.get("projects", []):
        methods = "".join("<li>%s</li>" % e(step) for step in project["method"])
        guardrails = "".join("<li>%s</li>" % e(rule) for rule in project["guardrails"])
        sources = " · ".join('<a href="%s" rel="noopener noreferrer" target="_blank">Source %d</a>' %
                             (e(url), i + 1) for i, url in enumerate(project["sources"]))
        agenda_cards.append(f"""
<article class="agenda-card">
  <div class="card-topline"><span>PRIORITY {int(project['priority']):02d}</span><span class="status">{e(project['area'])}</span></div>
  <h3>{e(project['title'])}</h3>
  <p><strong>Research question:</strong> {e(project['question'])}</p>
  <details><summary>Method, deliverable and safeguards</summary>
    <ol>{methods}</ol>
    <p><strong>Deliverable:</strong> {e(project['deliverable'])}</p>
    <ul>{guardrails}</ul>
  </details>
  <div class="source-links">{sources}</div>
</article>""")
    concordance_cards = []
    for concordance in concordances:
        witness_rows = []
        for witness in concordance["composition_witnesses"]:
            loc = witness["tablet_location"]
            place = " · ".join(str(loc.get(key)) for key in ("surface", "column", "physical_line")
                               if loc.get(key) not in (None, "", "not established"))
            if not place:
                place = "Physical coordinates not established"
            witness_rows.append("<li><strong>%s</strong> — %s. %s</li>" %
                                (e(witness["composition"]), e(place), e(witness["witness_reading_status"])))
        concordance_cards.append(
            '<article class="artifact-card concordance-card"><div class="card-topline"><span>MANUSCRIPT CONCORDANCE</span><span class="status">%s</span></div><h3>%s</h3><p><strong>Artifact:</strong> %s · %s</p><ul>%s</ul><div class="source-links"><a href="/data/research/concordances/%s.json">Open full concordance (JSON)</a></div></article>' %
            (e(concordance["status"]), e(concordance["title"]),
             e(concordance["artifact"].get("shelfmark", "")),
             e(concordance["artifact"].get("cdli_id", "")),
             "".join(witness_rows), e(concordance["id"])))
    node_labels = {node["id"]: node.get("label", node["id"]) for node in graph.get("nodes", [])}
    network_cards = []
    for case in graph.get("case_studies", []):
        people = " · ".join(e(node_labels.get(person_id, person_id)) for person_id in case.get("people", []))
        documents = " · ".join(e(node_labels.get(document_id, document_id)) for document_id in case.get("documents", []))
        open_questions = "".join("<li>%s</li>" % e(question) for question in case.get("open_questions", []))
        network_cards.append(f"""
<article class="artifact-card network-card" id="network-{e(case['id'])}">
  <div class="card-topline"><span>HISTORICAL NETWORK PILOT</span><span class="status">{e(case.get('time_span', 'Dates under review'))}</span></div>
  <h3>{e(case['title'])}</h3>
  <p>{e(case['summary'])}</p>
  <p><strong>People mapped:</strong> {people}</p>
  <p><strong>Documents mapped:</strong> {len(case.get('documents', []))}</p>
  <details><summary>Evidence boundaries and next questions</summary>
    <p>{e(case.get('method_note', ''))}</p>
    <ul>{open_questions}</ul>
    <p><strong>Document records:</strong> {documents}</p>
  </details>
  <div class="source-links"><a href="/data/research/relationships.json">Open evidence graph (JSON)</a></div>
</article>""")
    return f"""<!doctype html>
<html lang="en" data-theme="auto">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Discover the Ancient World | The Book and Me</title>
<meta name="description" content="Explore ancient manuscripts, papyri, inscriptions and documentary archives through a source-first research register connected to The Book and Me's chronological library.">
<link rel="canonical" href="{BASE}/discover/">
<link rel="stylesheet" href="../assets/app.css">
<link rel="icon" href="../assets/favicon.svg" type="image/svg+xml">
<meta name="theme-color" content="#eee7d9">
<meta property="og:type" content="website">
<meta property="og:site_name" content="The Book and Me">
<meta property="og:title" content="Discover the Ancient World | The Book and Me">
<meta property="og:description" content="Read the texts. Discover the history. Follow the evidence.">
<meta property="og:url" content="{BASE}/discover/">
<script type="application/ld+json">{json.dumps({"@context":"https://schema.org","@type":"CollectionPage","name":"The Ancient World Research Register","description":data["description"],"url":BASE+"/discover/","isPartOf":{"@type":"WebSite","name":"The Book and Me","url":BASE+"/"},"dateModified":data["updated"],"numberOfItems":len(data["records"])}, ensure_ascii=False)}</script>
<style>
.discover-wrap{{box-sizing:border-box;width:100%;min-width:0;max-width:58rem;margin:0 auto;padding:1.5rem 1rem 4rem;overflow-wrap:anywhere}}
.discover-crumb{{font:600 .72rem var(--mono);letter-spacing:.08em;text-transform:uppercase;color:var(--ink-faint);margin:.5rem 0 1.1rem}}
.discover-hero{{padding:1.5rem 0 1.6rem;border-bottom:1px solid var(--rule)}}
.discover-eyebrow{{font:600 .72rem var(--mono);letter-spacing:.1em;text-transform:uppercase;color:var(--rubric)}}
.discover-hero h1{{font:600 clamp(2rem,6vw,3.4rem)/1.06 var(--serif);max-width:16ch;margin:.55rem 0 .8rem;color:var(--ink)}}
.discover-deck{{max-width:44rem;font-size:1.08rem;line-height:1.65;color:var(--ink-soft)}}
.discover-hero-note{{margin-top:1rem;padding:.85rem 1rem;border-left:3px solid var(--gilt);background:var(--raised);font-size:.9rem;line-height:1.55}}
.discover-actions{{display:flex;flex-wrap:wrap;gap:.5rem;margin-top:1.2rem}}
.discover-actions a{{display:inline-block;padding:.55rem .85rem;border:1px solid var(--rule);border-radius:var(--radius);color:var(--ink);text-decoration:none;font-size:.9rem}}
.discover-actions a:first-child{{background:var(--accent);border-color:var(--accent);color:var(--raised)}}
.discover-section{{margin:2rem 0}}
.discover-section h2{{font:600 1.55rem/1.2 var(--serif);margin:0 0 .45rem}}
.discover-section>p{{color:var(--ink-soft);line-height:1.6}}
.research-tools{{display:flex;gap:.6rem;align-items:center;flex-wrap:wrap;margin:1rem 0}}
.research-tools input{{flex:1 1 16rem;min-width:0;padding:.7rem .8rem;border:1px solid var(--rule);border-radius:var(--radius);background:var(--raised);color:var(--ink);font:inherit}}
.research-count{{font: .78rem var(--mono);color:var(--ink-faint)}}
.research-grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem}}
.research-card,.artifact-card,.agenda-card{{min-width:0;padding:1.1rem 1.15rem;background:var(--raised);border:1px solid var(--rule-soft);border-radius:var(--radius);box-shadow:var(--shadow)}}
.card-topline{{display:flex;justify-content:space-between;gap:.5rem;align-items:start;font:.68rem var(--mono);letter-spacing:.05em;color:var(--ink-faint);text-transform:uppercase}}
.card-topline>*{{min-width:0;overflow-wrap:anywhere}}
.status{{color:var(--good);text-align:right}}
.research-card h2{{font:600 1.35rem/1.2 var(--serif);margin:.65rem 0 .3rem}}
.card-kind{{font-size:.82rem;color:var(--ink-faint);margin:.2rem 0 .8rem}}
.scale{{padding:.75rem .85rem;background:var(--paper-2);border-radius:7px;font-size:.88rem;line-height:1.5}}
.research-card h3,.agenda-card h3{{font:600 .76rem var(--mono);letter-spacing:.06em;text-transform:uppercase;color:var(--rubric);margin:1rem 0 .3rem}}
.research-card p,.agenda-card p{{font-size:.91rem;line-height:1.58;color:var(--ink-soft)}}
.research-card details{{margin-top:.9rem;padding-top:.8rem;border-top:1px solid var(--rule-soft)}}
.research-card summary{{cursor:pointer;font-weight:600;font-size:.9rem}}
.research-card li{{font-size:.87rem;line-height:1.5;margin:.35rem 0}}
.source-links{{margin-top:1rem;font-size:.86rem;line-height:1.7}}
.source-links a{{color:var(--accent);text-underline-offset:.15em}}
.method-panel{{padding:1rem 1.1rem;background:var(--raised);border:1px solid var(--rule-soft);border-radius:var(--radius)}}
.method-panel li{{margin:.4rem 0;line-height:1.5;font-size:.9rem}}
.next-steps{{padding:1.1rem;border:1px solid var(--rule);border-radius:var(--radius)}}
.next-steps a{{color:var(--accent)}}
@media(max-width:720px){{.research-grid{{grid-template-columns:1fr}}.discover-wrap{{padding:1rem .9rem 3rem}}.card-topline{{font-size:.62rem}}}}
@media(prefers-reduced-motion:reduce){{*,*::before,*::after{{scroll-behavior:auto!important;transition:none!important}}}}
</style>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="topbar">
  <a class="brand" href="/" aria-label="The Book and Me home"><span class="brand-text"><span class="brand-name">The Book</span><span class="brand-sub">written order, or as a story</span></span></a>
  <nav class="nav" aria-label="Main">
    <a href="/">Home</a><a href="/contents/">Contents</a><a href="/timeline/">Timeline</a><a href="/threads/">Threads</a><a href="/places/">Places</a><a href="/discover/" aria-current="page">Discover</a>
  </nav>
</header>
<main id="main" class="discover-wrap">
  <p class="discover-crumb"><a href="/">The Book and Me</a> / Discover</p>
  <section class="discover-hero">
    <div class="discover-eyebrow">The ancient world research register · Updated {e(data['updated'])}</div>
    <h1>Read the texts. Discover the history. Follow the evidence.</h1>
    <p class="discover-deck">The Book and Me already brings ancient writings together in chronological order. This research layer follows the surviving record outward: manuscripts, letters, receipts, inscriptions, fragments, languages, people and places that help us understand the world around the texts.</p>
    <p class="discover-hero-note"><strong>Research, not mythology:</strong> Every entry begins with a real institution or scholarly platform. These are collection-level research leads, not claims that we have discovered an unknown manuscript or that an item is untranslated. We verify each artifact before making a claim about it.</p>
    <div class="discover-actions"><a href="#research-register">Explore research leads</a><a href="#artifact-audits">Inspect named manuscripts</a><a href="#research-agenda">See the research programme</a><a href="/contents/">Read the library</a><a href="/timeline/">Explore the timeline</a><a href="/places/">Explore places</a></div>
  </section>
  <section class="discover-section" id="research-register">
    <h2>Where the evidence is waiting</h2>
    <p>Start with collections that preserve everyday documents as well as literary and religious texts. Search by institution, language, material or subject. The next stage is to audit individual catalogue records and publication histories.</p>
    <div class="research-tools"><label class="sr-only" for="research-search">Search research leads</label><input id="research-search" type="search" placeholder="Search collections, manuscripts, research projects…" autocomplete="off"><span class="research-count" id="research-count" aria-live="polite">{len(data['records'])} leads · {len(audits['targets'])} artifacts · {len(agenda['projects'])} projects</span></div>
    <div class="research-grid" id="research-grid">{''.join(cards)}</div>
    <p id="research-empty" hidden>No research records match that search. Try a manuscript identifier, language, institution or document type.</p>
  </section>
  <section class="discover-section" id="artifact-audits">
    <h2>Named manuscripts: the artifact audit queue</h2>
    <p>These are specific, identifiable witnesses already relevant to the library. Each is a research target, not a claim of an unpublished discovery. The queue separates physical evidence, transcription, translation, rights, and novelty review.</p>
    <div class="research-grid">{''.join(audit_cards)}</div>
  </section>
  <section class="discover-section" id="historical-networks">
    <h2>People, families and documentary networks</h2>
    <p>Relationships are built from named documents, not name-matching alone. Biological parentage, adoption, legal or social parentage, marriage, siblinghood, enslavement and manumission are kept distinct, with uncertain links marked.</p>
    <div class="research-grid">{''.join(network_cards) or "<p>No historical network case studies have been published yet.</p>"}</div>
  </section>
  <section class="discover-section" id="research-agenda">
    <h2>The first five deep investigations</h2>
    <p>These projects turn the collection leads into testable research. Each has a defined question, repeatable method, deliverable, and rules against overstating novelty.</p>
    <div class="research-grid">{''.join(agenda_cards)}</div>
  </section>
  <section class="discover-section" id="manuscript-concordances">
    <h2>Manuscript concordances</h2>
    <p>Witness-by-witness maps from physical artifacts to compositions, editions, line references and unresolved readings. Reconstructed and inferred coordinates are distinguished from directly published readings.</p>
    <div class="research-grid">{''.join(concordance_cards)}</div>
  </section>
  <section class="discover-section">
    <h2>How we decide what is actually new</h2>
    <div class="method-panel"><ol>{policy}</ol></div>
  </section>
  <section class="discover-section next-steps">
    <h2>Continue the investigation inside The Book and Me</h2>
    <p>Use the existing library as the starting point, then follow the historical evidence without confusing a contextual parallel with proof.</p>
    <p><a href="/contents/">Read the chronological library</a> · <a href="/threads/">Follow a question through the texts</a> · <a href="/timeline/">Compare chronology</a> · <a href="/places/">Explore biblical places</a> · <a href="/#/accuracy">See the accuracy record</a></p>
  </section>
  <footer class="foot"><p><a href="/">Return to The Book and Me</a> · <a href="/about/">About the project</a> · <a href="/contact/">Contact</a></p><p>Source data checked {e(data['updated'])}. Catalogue descriptions are attributed to their holding institutions. Translation and image rights are assessed separately.</p></footer>
</main>
<script>
(function() {{
  var input = document.getElementById("research-search");
  var cards = Array.prototype.slice.call(document.querySelectorAll(".research-card, .artifact-card, .agenda-card"));
  var count = document.getElementById("research-count");
  var empty = document.getElementById("research-empty");
  if (!input) return;
  input.addEventListener("input", function() {{
    var q = input.value.trim().toLowerCase();
    var shown = 0;
    cards.forEach(function(card) {{
      var haystack = (card.getAttribute("data-search") || card.textContent || "").toLowerCase();
      var match = !q || haystack.indexOf(q) !== -1;
      card.hidden = !match;
      if (match) shown += 1;
    }});
    count.textContent = shown + " of " + cards.length + " research records";
    empty.hidden = shown !== 0;
  }});
}}());
</script>
</body>
</html>
"""


def add_sitemap_entry(docs: Path, updated: str) -> None:
    ET.register_namespace("", NS)
    loc = BASE + "/discover/"
    for name in ("sitemap.xml", "sitemap-priority.xml"):
        path = docs / name
        if not path.exists():
            continue
        tree = ET.parse(path)
        root = tree.getroot()
        existing = {node.text for node in root.findall(".//{%s}loc" % NS)}
        if loc not in existing:
            url = ET.SubElement(root, "{%s}url" % NS)
            ET.SubElement(url, "{%s}loc" % NS).text = loc
            ET.SubElement(url, "{%s}lastmod" % NS).text = updated
        tree.write(path, encoding="utf-8", xml_declaration=True)


def build(source: Path = SOURCE, docs: Path = ROOT / "docs", audits_source: Path = ROOT / "source" / "research" / "artifact-audits.json", graph_source: Path = ROOT / "source" / "research" / "relationships.json", dossier_dir: Path = ROOT / "source" / "research" / "dossiers", agenda_source: Path = ROOT / "source" / "research" / "agenda.json", concordance_dir: Path = ROOT / "source" / "research" / "concordances") -> None:
    data = load_and_validate(source)
    audits = load_audits(audits_source)
    graph = load_graph(graph_source)
    dossiers = load_dossiers(dossier_dir)
    agenda = load_agenda(agenda_source)
    concordances = load_concordances(concordance_dir)
    (docs / "discover").mkdir(parents=True, exist_ok=True)
    (docs / "data" / "research").mkdir(parents=True, exist_ok=True)
    (docs / "discover" / "index.html").write_text(render(data, audits, agenda, concordances, graph), encoding="utf-8")
    (docs / "data" / "research" / "records.json").write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8")
    (docs / "data" / "research" / "artifact-audits.json").write_text(
        json.dumps(audits, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8")
    (docs / "data" / "research" / "relationships.json").write_text(
        json.dumps(graph, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8")
    (docs / "data" / "research" / "dossiers").mkdir(parents=True, exist_ok=True)
    for dossier in dossiers:
        (docs / "data" / "research" / "dossiers" / (dossier["id"] + ".json")).write_text(
            json.dumps(dossier, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8")
    (docs / "data" / "research" / "dossiers-index.json").write_text(
        json.dumps([{"id": d["id"], "title": d["title"], "status": d["status"],
                     "novelty_status": d["novelty_status"]} for d in dossiers],
                   ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8")
    (docs / "data" / "research" / "agenda.json").write_text(
        json.dumps(agenda, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8")
    (docs / "data" / "research" / "concordances").mkdir(parents=True, exist_ok=True)
    for concordance in concordances:
        (docs / "data" / "research" / "concordances" / (concordance["id"] + ".json")).write_text(
            json.dumps(concordance, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8")
    add_sitemap_entry(docs, data["updated"])
    import research_links
    research_links.apply(docs, data["updated"])
    print("  research leads : %d" % len(data["records"]))
    print("  artifact audits: %d" % len(audits["targets"]))
    print("  evidence edges : %d" % len(graph["edges"]))
    print("  dossiers       : %d" % len(dossiers))
    print("  agenda projects: %d" % len(agenda["projects"]))
    print("  concordances   : %d" % len(concordances))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--docs", type=Path, default=ROOT / "docs")
    args = parser.parse_args()
    build(args.source, args.docs)
