# The Book and Me — Fact-First Scripture Study Experience

Status: product and implementation specification for the rewrite branch. This document describes proposed work; it does not claim all features are already implemented.

## North star

Make The Book and Me a rigorous, welcoming study environment where readers move from the text itself to context, compare what is known with what is debated, test their understanding, and retain their own notes—without the site presenting interpretation as established fact.

Support deep study across traditions, not a single denominational conclusion.

## Repository assets we can build on (observed)

- A searchable chronological library. README currently documents 174 works, 2,655 chapters, 40,867 numbered verses and about 1.25 million words. These counts should be generated from the build, never hard-coded.
- Public-domain texts primarily from the World English Bible with Deuterocanon, alongside identified historical public-domain editions for wider literature. Provenance is documented in README and manifest data.
- Work/chapter introductions in tools/chapter_intros.json and chapter notes in docs/data/chapter_notes.json. The editorial guidance says to hedge scholarly disagreement and avoid invented factual or doctrinal claims.
- Chronology based on scholarly composition-date ranges, with an explicit distinction between composition dates and narrated events or traditions.
- Canon comparison (docs/data/canon.json), coverage/accuracy material and named limitations.
- Thirteen validated cross-text thematic threads (docs/data/threads.json), with references resolved against the published corpus.
- Place and mention data, maps, manuscript witnesses (docs/data/manuscripts.json), lexicon/index data, findings, traditions, stories and other source apparatus.
- Audio/listening, saved verses, notes, diary/reading position/settings, optional accounts and sync, offline behavior, guide/support payments via Stripe, and existing automated browser/Python tests.

These are valuable existing capabilities to integrate and improve—not an excuse to invent facts or duplicate existing systems.

## Study loop

1. Read the passage. Text remains primary and core chapter pages should remain crawlable without JavaScript where static publishing already supports it.
2. Observe. Mark people, places, repeated words, structure, commands, questions, contrasts, quotations and events. Distinguish explicit observation from inference.
3. Contextualize. Show relevant cross-references, composition-date range, neighboring works, places, manuscript witnesses and historical notes only when repository sources support them.
4. Compare. Present canon/tradition scope, textual witnesses and scholarly alternatives without flattening genuine differences into false consensus.
5. Understand. Explain terms through the local lexicon and cited records; link back to passage.
6. Practice retrieval. Passage-specific recall prompts and quizzes derive from verified text and references. No fabricated verses, names, dates or answer keys.
7. Reflect and retain. Notes, highlights, bookmarks, reading plan and progress are user-authored. Sync remains optional and privacy-explicit.
8. Follow a question. Use existing validated threads and maps to trace a theme through the corpus and historical setting.

## Proposed standout features

### Evidence cards beside the passage
A concise panel with “What the text says,” “What the source records,” and “What is debated.” Every factual claim links to an internal source record; scholarly ranges retain uncertainty; doctrinal views are attributed to a tradition or named source.

### Study mode that never outranks the text
Reader modes: Text, Study, Compare, Recall. Context is progressively revealed to keep the mobile reading flow clear. The passage, translation/source edition, and editorial commentary remain visually distinct.

### Typed relationship explorer
Use existing threads, canon, place, mention, manuscript, lexicon and index datasets. Label relationships accurately: quotation/allusion, shared theme, named place, manuscript witness, lexical entry, or editorial comparison. Never label a thematic parallel as a quotation.

### Fact-first learning paths
Paths can include:
- How a text quotes or reuses an earlier text, showing both passages and exact quotation status.
- Jerusalem to Rome in Acts, using the text and place/mention data; distinguish narrative claims from external historical corroboration.
- How canons differ, using canon data and identifying the traditions represented.
- Manuscripts and textual transmission, using witness records, dates, repositories and caveats.
- A chronological reading path, retaining the distinction between composition date and narrated event date.

Every stop must be grounded and inspectable.

### Deterministic recall and quiz engine
Question types: locate a reference; identify people/things explicitly named; sequence events described in a passage; recall a phrase validated against the selected translation; identify an earlier passage when a cross-reference record supports it; match a place/manuscript/lexicon record to its sourced description; classify a claim as text, dataset, scholarly reconstruction or tradition-specific teaching.

Each item stores evidence references, answer key, generation method and ambiguity status. Multiple valid answers must be accepted or the question omitted. A score must never depend on a disputed interpretation.

### Tradition and textual-history comparison
Respectful columns for named traditions, with clear limits. Canon data is a scope comparison, not a ranking. Manuscript records explain what a witness preserves and what it cannot establish. Differences are displayed, not silently “fixed.”

### Personal Study Desk
Integrate existing saved verses, notes, diary, reading position, listening settings and optional sync into a workspace: continue reading, review prompts, notes/highlights, saved references, path progress, and export of user-owned data. Do not turn private notes into advertising or training data. Accountless/local-first remains the default where the architecture supports it.

### Mobile-first clarity
Single-column reader first; expandable context; usable tap targets; keyboard focus; semantic headings; reduced motion; adjustable type and contrast. Avoid a dashboard that crowds the chapter. Performance and readability are release gates.

## Strict fact policy

Tag study content by evidence class:
- TEXT — directly present in the displayed translation; cite book/chapter/verse.
- DATASET — structured local data; cite its record and source where available.
- SOURCE — named publication, manuscript institution, or edition; provide attribution.
- SCHOLARLY RANGE — reconstruction or dating; retain range, qualifiers and debate.
- TRADITIONAL CLAIM — attributed to a named tradition, confession or document.
- EDITORIAL — site-authored organization/explanation, explicitly labeled.
- USER NOTE — reader content, never confused with site-authored evidence.

Rules:
- No uncited claim in a fact card.
- Do not claim universal scholarly agreement unless verified by the source.
- No fabricated citations, manuscript dates, archaeological findings, locations or Hebrew/Greek etymologies.
- A map pin reflects a recorded identification; it is not proof beyond dispute. Display uncertainty/source where available.
- Keep text, manuscript evidence, historical reconstruction, theology and devotional reflection separate.
- If sources are silent, say “This collection does not establish that.”
- Generated content never replaces the scripture text.
- Show source translation/edition and respect copyright/license boundaries.
- Any AI-assisted explanation must be source-grounded, inspectable and labeled; human review before publication.

## Engineering requirements

1. Data remains source of truth. Read current JSON; avoid duplicate hand-written arrays. Define schemas for claim cards, learning paths and quiz items.
2. Reference resolver: every study item resolves to a known work/chapter/verse or known structured record. Fail build on dangling references.
3. Deterministic core: retrieval, answers, citations, chronology and maps are testable. AI may draft editorial material only with grounding and review.
4. Static-first SEO: useful unique HTML, stable URL, self-canonical, appropriate metadata and internal links. Sitemap only includes canonical, index-eligible pages. Do not index thin autogenerated quiz variants or private pages.
5. Privacy/security: private user content stays private; sync optional; Stripe/worker behavior preserved; no secrets committed.
6. Feature parity and migration: preserve route IDs, saved-reference compatibility, reading position, account data shapes and working features unless migration is deliberate and tested.
7. Quality gates: reference correctness, provenance, accessibility, mobile layout, offline behavior, accounts, Stripe display, reader routing, crawlability, sitemap, security headers and performance.
8. Rewrite branch is not production. Preview and review first; owner approves merge/deployment.

## Build order

### Stage A — foundations
Inventory features, routes, datasets, source provenance and integrations. Baseline full build/test suites. Complete indexability audit and validate representative routes. Add claim schema and deterministic reference resolver.

### Stage B — study surface
Build mobile-first Study mode using existing notes, lexicon, places, threads, manuscripts and cross-reference data. Add typed evidence cards and validated learning paths.

### Stage C — active learning
Implement deterministic recall quizzes and review queue. Integrate progress into existing local-first reading-state/account system. Export user-owned notes/progress.

### Stage D — architecture and design
Refactor UI modules around the study loop, not an unrelated cosmetic redesign. Preserve URLs/data; replace modules only after parity tests.

### Stage E — verification and release
Run full suites/build, audit sitemap and critical routes, preview, document release/rollback. Owner explicitly approves merge and production deployment.

## Acceptance criteria

- Every factual study claim has inspectable source and evidence class.
- Every quiz item resolves to the actual text and has a validated answer.
- Uncertainty and tradition-specific perspectives are honest.
- A reader can trace passage to context and back in one or two taps.
- Study mode is accessible and mobile-readable; Text-only remains excellent.
- User notes/progress/account sync are preserved and not repurposed.
- No feature loss, broken canonical chapter URLs, or accidental indexing of private/thin pages.
- Learning supports observation, context, comparison, recall and reflection without claiming to settle contested interpretation.

## Grounded example: Acts 1:8

TEXT: Acts 1:8 in the repository's World English Bible chapter data says the disciples will receive power when the Holy Spirit comes upon them and will be witnesses in Jerusalem, all Judea and Samaria, and to the uttermost parts of the earth.

A study path can ask learners to observe the geographic sequence, then navigate through Acts passages and existing place data. The passage itself supports that sequence. The product must not claim each event's location is archaeologically confirmed unless an independent source record supports that additional claim.

This is the model: a clear question, the actual verse, validated linked records, and an honest boundary between what is written and what is inferred.
