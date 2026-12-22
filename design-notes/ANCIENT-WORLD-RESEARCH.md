# Ancient World Research Layer — implementation and evidence policy

**Branch:** `dev/ancient-world-research`  
**Status:** First implementation slice; not a claim of new artifact discoveries.  
**Production:** No production deployment or merge is authorized by this work.

## Product purpose

Extend The Book and Me's existing chronological library with a source-first route into the surviving documentary record. The library remains the primary reading experience. Discover is a connected research layer, not a replacement library or a separate brand.

## Existing assets to reuse

- `docs/data/manifest.json`: the 174-work chronological corpus and its source/coverage notes.
- `docs/data/manuscripts.json`: the existing manuscript-witness relationships; do not duplicate these as newly discovered artifacts.
- `docs/data/findings.json`: the existing accuracy ledger and documented gaps.
- `docs/data/places/` and `docs/data/mentions.json`: the existing place and passage evidence.
- `docs/data/threads.json`: existing question-led cross-text pathways.
- Existing static chapter pages, Timeline, Threads, Places, Accuracy, and Contents.

## First slice delivered by this branch

1. A source registry at `source/research/records.json`.
2. A deterministic, standard-library-only builder at `tools/build_research.py`.
3. A crawlable `/discover/` page with progressive-enhancement search, clear links into the existing library, and source/rights/translation caveats.
4. A generated public JSON index at `docs/data/research/records.json`.
5. A sitemap entry for `https://thebookandme.com/discover/`.
6. A navigation and footer entry in the existing homepage shell.
7. CI and Cloudflare staging hooks, plus unit tests.

The initial records are collection-level research leads: Elephantine, Leipzig papyri and ostraca, the John Rylands papyri, and Papyri.info. These are not presented as four new discoveries. Each entry states what the institution says, what we should investigate next, and what cannot yet be claimed.

## Research status vocabulary

- **Collection lead:** a collection-level opportunity; no artifact-level novelty claim.
- **Catalogue audited:** individual identifiers and catalogue metadata checked.
- **Publication history checked:** printed/digital editions and bibliography reconciled.
- **Transcription checked:** original-language transcription inspected and cited.
- **Translation checked:** existing translations and their editions compared.
- **Specialist reviewed:** a qualified domain specialist reviewed the proposed reading or analysis.
- **New finding:** only used after evidence supports a specific, reproducible new result.

"Unpublished", "untranslated", "unread", "lost", "unknown", and "newly discovered" are not interchangeable. Never infer one from another.

## Required artifact-level record

Every future artifact record should carry, where available:

- stable holding-institution shelfmark / inventory number;
- institution, collection, and canonical catalogue URL;
- material, dimensions, language, script, palaeographic or scientific dating;
- findspot and provenance, with uncertainty;
- image URI and separate image rights;
- diplomatic transcription and encoding format;
- transliteration and translation, each with editor, edition, date, and license;
- publication history and bibliography;
- joins / related fragments, with evidence and confidence;
- named entities and places, linked to authority records;
- relevant biblical passages, with relationship type and justification;
- uncertainty, alternative readings, and unresolved questions;
- full audit trail, reviewer, and revision history.

No artifact-level field should be filled by guessing. Unknown is a valid value.

## Evidence relationship types

Use explicit relationship labels: direct quotation, identifiable allusion, shared wording, shared theme, same named person, same place, same administrative context, chronological overlap, manuscript witness, or editorial comparison. A thematic parallel is never silently upgraded to a quotation or corroboration.

## Translation and publication policy

- Reuse an existing scholarly translation only within its license and with attribution.
- A public-domain ancient text does not make a modern photograph, edition, apparatus, or translation public domain.
- A fresh translation requires source-language competence, a reproducible transcription, notes on damaged/uncertain readings, and independent review for high-stakes claims.
- AI may assist with discovery, collation, draft explanation, or transcription triage; it must not be represented as a qualified translator or substitute for specialist review.
- Publish the original reading, transliteration, translation, and editorial explanation as separate layers.

## Integration plan

Phase 1 (this branch): Discover register, source links, evidence policy, build and sitemap integration.

Phase 2: catalogue-level audits for the first four collections; import only permitted metadata; reconcile stable identifiers and publication history.

Phase 3: add artifact records and source cards to relevant chapter/place views through small, typed data contracts. Do not add a broad client-side bundle or modify account sync.

Phase 4: connect records to Threads and Search with explicit relationship types and source citations. Private user Threads remain local-only and are not research corpus data.

Phase 5: publish reproducible datasets, versioned dossiers, correction history, and specialist-reviewed research notes. Use persistent identifiers such as DOIs only when actually issued by an appropriate repository.

## Non-negotiable engineering constraints

- Static-first and useful without JavaScript.
- Generated output comes only from tracked source files and deterministic builders.
- No new external runtime dependency.
- No new account, sync, persistence, or Worker behavior in Phase 1.
- No broad rewrite of `docs/assets/app.js`.
- Preserve the existing reader, chapter corpus, routes, saved data, audio, maps, Stripe, and account behavior.
- Include the research page in the sitemap only after it has substantive content and a canonical URL.
- Keep the page small, mobile-first, accessible, and in the existing visual language.
- Tests must verify unique IDs, HTTPS sources, explicit next steps, translation-status restraint, deterministic output, and sitemap inclusion.

## Acceptance criteria

- `python3 -m unittest discover -s tests/python -t tests/python -v` passes.
- `./tools/lint.sh` passes.
- `./tools/build.sh` is deterministic and generates the Discover page.
- The CI data job rebuilds the page after `build_pages.py` and includes it in indexability checks.
- Cloudflare staging includes `/discover/` and its JSON data without deploying.
- Browser checks prove the new page loads, search filters cards, links return to existing site features, and mobile layout has no overflow.
- Existing homepage, reader, Threads, Places, Timeline, offline, and account tests remain green.

## Primary institutional sources checked for the seed register

- Elephantine project: https://elephantine.smb.museum/project/ and https://elephantine.smb.museum/
- Leipzig University Library: https://www.ub.uni-leipzig.de/en/research-library/digital-collections/papyri-and-ostraca and https://papyri.uni-leipzig.de/
- University of Manchester / John Rylands: https://www.library.manchester.ac.uk/rylands/special-collections/subject-areas/classics-ancient-history/
- Papyri.info: https://www.papyri.info/ and https://www.papyri.info/docs/dclp

These are institutional descriptions and platform documentation. They support the collection-level statements in the register; they do not establish that a particular artifact is untranslated or that a new discovery has been made.


## Expanded research build (2026-12-20)

The register now includes six collection/platform leads. Two new leads are especially important:

- **Cuneiform Digital Library Initiative (CDLI):** CDLI reports more than 400,000 electronically catalogued exemplars from a corpus estimated above 500,000. Its documented API supports structured metadata, inscriptions, linked-data formats, and bibliography exports. The TUA-CH programme (2026–2029) is updating access to Sumerian literature and developing multilingual cuneiform resources. This is a high-priority data-integration opportunity, not a claim that 400,000 texts are untranslated.
- **John Rylands Cairo Genizah fragments:** Manchester's Arabic Manuscripts guide describes almost 1,500 uncatalogued paper and parchment fragments, most from the Ben Ezra Synagogue Genizah. This is a distinct collection from the approximately 1,200 additional unpublished papyrus pieces.

The source register now also includes a separate six-item artifact audit queue:
- Great Isaiah Scroll (1QIsaᵃ)
- Pesher Habakkuk (1QpHab)
- Papyrus Rylands 457 (P52)
- Codex Sinaiticus
- Codex Alexandrinus
- Nash Papyrus

An explicit evidence graph currently contains nine cited edges connecting these witnesses to existing work pages. The graph labels each edge by relationship type and does not imply authorship, dependence, or theological conclusions.

The first artifact dossier is P52. It establishes a reusable record format for stable identifiers, institutional catalogue links, physical description, transcription status, translation status, rights, research questions, and a dated audit trail. It explicitly classifies P52 as a well-known published artifact, not a new discovery.

The Discover search now spans collection leads and artifact audit cards. Generated outputs include the collection registry, artifact audit queue, relationship graph, dossier index, and P52 dossier JSON.

## Additional primary-source documentation

- CDLI about and corpus scope: https://cdli.earth/about
- CDLI REST API: https://cdli.earth/docs/api
- CDLI TUA-CH programme: https://cdli.earth/postings/239
- CDLI terms of use: https://cdli.earth/terms-of-use
- Manchester Greek Papyri catalogues: https://www.library.manchester.ac.uk/rylands/special-collections/search/published-catalogues/greek-papyri/
- Manchester Arabic Manuscripts collection record: https://www.library.manchester.ac.uk/rylands/special-collections/a-to-z/detail/?mms_id=992983876704001631
- P52 manuscript record: https://manuscripts.csntm.org/manuscript/View/GA_P52
- Codex Sinaiticus transcription and licence: https://www.codexsinaiticus.org/en/project/transcription_download.aspx

## Remaining phases

- Build a catalogue connector/importer for CDLI and Papyrus-Portal using their documented access methods and terms. The importer must pin source versions and preserve upstream identifiers.
- Conduct publication-history audits before assigning "unpublished" or "untranslated" statuses.
- Produce specialist-reviewed transcription/translation comparisons, beginning with a controlled witness such as P52 and the downloadable Codex Sinaiticus XML. The Codex Sinaiticus transcription is CC BY-NC-SA 3.0, which is not automatically compatible with commercial reuse on this site.
- Extend the graph to people, places, dates, and documentary contexts using authority identifiers and confidence-rated relationships.
- Integrate small, cited evidence summaries into existing work pages through a typed static data contract, without modifying account sync or creating a large browser bundle.
- Reuse the existing site search where possible; do not create a competing global search engine.
- Publish dossier corrections and review history; specialist review is required before any novelty claim.


The P52 pilot has now also been added to the existing manuscript-witness source (`tools/manuscripts.py`) and mapped to the existing John work page. The standard manuscript builder validates the work and witness identifiers; the site can therefore present P52 in the same established manuscript panel as its other witnesses rather than introducing a competing evidence UI.

The evidence graph now includes Qumran as a place node and explicit `found_at` edges for the Great Isaiah Scroll and Pesher Habakkuk. It contains 16 nodes and 11 source-cited edges.

The research agenda is now a generated part of Discover, with five testable deep-investigation projects: post-ETCSL Sumerian literature, the additional Rylands papyri, the Cairo Genizah fragments, Elephantine family/document networks, and Codex Sinaiticus transcription comparison. The P52 card links directly to its versioned JSON dossier.
