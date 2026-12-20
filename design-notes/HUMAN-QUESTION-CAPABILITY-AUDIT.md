# Human-question capability audit

**Purpose:** Make The Book and Me useful to a curious reader asking the widest reasonable range of questions, while preserving source fidelity, transparent method, privacy, accessibility, and mobile performance.

**Baseline:** This audit branch starts from `main` commit `5fc87e2507d4d1899d197faa30d1714aa44ceb43`. It does not change production code, deployment configuration, source text, or account data.

## Product promise

The feature should help a reader investigate a question, not manufacture certainty. It must distinguish:
- what a source text explicitly says;
- what is a lexical or conceptual retrieval match;
- what is an editorial or scholarly interpretation;
- what is disputed, absent, uncertain, or outside the library;
- what the search did not inspect or could not retrieve.

A result must never imply that a handful of selected verses are the complete answer.

## Confirmed baseline constraints

The current question builder:
- extracts at most ten subject terms;
- accepts up to 500 characters;
- uses a curated, finite related-vocabulary map;
- retrieves passages through chapter postings and literal word-prefix matches;
- ranks by direct-term overlap, with related terms weighted lower;
- displays at most sixteen stops and at most two chapters per work;
- retains one best verse per chapter in the generated stop;
- labels the method as word matching rather than theological inference;
- can add canon, manuscript, and place context;
- saves question Threads and notes locally.

These are performance-conscious choices, but they create coverage boundaries that must be visible and tested.

## Capability matrix

| Question family | Example | Required behavior | Baseline assessment |
|---|---|---|---|
| Definition / meaning | What does covenant mean in these writings? | Retrieve definitions, usage, and context; distinguish different senses | Partial: lexical matching only |
| Development over time | How does resurrection develop across the writings? | Show dated evidence, chronological shifts, and uncertainty in dating | Partial: chronology display, no explicit development analysis |
| Comparison | How do Exodus and Deuteronomy differ on this? | Retrieve both sides, align themes, avoid collapsing differences | Missing as a dedicated mode |
| Contradiction / tension | Where do the texts disagree about outsiders? | Surface conflicting passages and explain the difference without forcing harmonization | Partial: curated example Threads, not general reasoning |
| Person / identity | Who was Melchizedek? | Resolve names, aliases, roles, and relevant appearances | Partial: word search |
| Event / sequence | What happened before and after the exile? | Build event references and sequence evidence; distinguish narrative order from composition order | Missing as a dedicated mode |
| Place / geography | Where was Bethel, and what happened there? | Resolve place aliases, map curated mentions, flag disputed identifications | Partial: place context records |
| Exact reference | What does Psalm 23:4 say? | Resolve book/chapter/verse exactly and link to the reading page | Must be integrated with existing reference resolver |
| Collection / canon | Which writings are in the wider Orthodox canon? | Answer from structured canon records, not word matches | Must use catalogue data |
| Manuscript / transmission | What is the earliest manuscript witness for this work? | Use manuscript records, distinguish witness date from composition date | Partial: context records only |
| Translation / wording | Where does this edition use this term? | State edition/source and show exact wording; do not claim a translation comparison unless data exists | Missing as a dedicated mode |
| Practical / ethical | What do the texts say about caring for widows? | Retrieve relevant passages and show differing contexts and periods | Partial: curated expansions |
| Open / ambiguous | What does the Bible say about the end? | Ask a focused clarification or show clearly labeled interpretations of the query | Missing ambiguity handling |
| Outside corpus | What did Josephus say about this? | State whether the source is in the library; never invent a quotation | Missing explicit out-of-corpus response |
| Multi-part question | Compare law, mercy, and sacrifice in the prophets and gospels | Preserve every requested subject and show coverage per subject | Partial: ten-term limit and sixteen-stop cap |

## Safe enhancement principles

1. Keep the existing deterministic retrieval path as the fallback and make every enhancement additive.
2. Add explicit question-intent detection only when confidence is adequate; otherwise show the ordinary evidence search or ask one short clarification.
3. Add structured resolvers for book references, people, places, collections, canon, manuscripts, and dates before attempting broad semantic interpretation.
4. Use a transparent evidence ledger: every claim shown to the reader must point to one or more source records or be labeled editorial context.
5. Preserve opposing evidence. Do not rank away a meaningful counterexample or imply consensus where the sources disagree.
6. Make coverage visible: requested subjects, subjects with evidence, subjects without a match, related vocabulary used, corpus limits, and result caps.
7. Keep source quotations exact and escape/render them safely. Never generate quotation text.
8. Keep chronology labels explicit: composition placement is not event date, and ranges or contested placements must remain qualified.
9. Keep private Threads and reflections local-first unless a separately reviewed, explicit sync policy says otherwise.
10. Do not increase reader payload size or parallel request fan-out without measured mobile performance tests.

## Required test families before release

- Query parsing: punctuation, diacritics, plurals, hyphens, apostrophes, references, numbers, long questions, and more than ten subjects.
- Intent: definition, comparison, chronology, person, place, event, canon, manuscript, translation, ethical theme, and ambiguous/out-of-corpus questions.
- Evidence integrity: every quotation equals the source record; every link resolves; every date and canon label comes from structured data.
- Coverage honesty: direct matches, related matches, unmatched subjects, omitted results, and result caps are disclosed.
- Counterevidence: tests prove that opposing evidence is not silently discarded by ranking or per-work caps.
- Failure modes: missing shard, malformed data, network failure, empty corpus result, and interrupted generation produce useful messages and allow retry.
- Accessibility: keyboard-only operation, screen-reader status updates, focus management, contrast, zoom, and small-screen reading.
- Performance: bounded requests, no unbounded match accumulation, realistic low-memory mobile test, and reader bundle-size budget.
- Persistence/privacy: save, edit, delete, export/import, reload, multi-tab behavior, and explicit proof that private Threads do not enter account sync.
- Deployment: Pages artifact, Worker build, live smoke test, and exact deployed commit SHA must all be separately verified.

## Release gates

A feature is not ready because it returns some verses or because a workflow is green. Release requires:
- all critical tests green on the exact combined commit;
- no unexplained source-data reconciliation differences;
- no unreviewed storage or privacy changes;
- no regressions in search, reader, audio, saved items, or Threads;
- production deployment identity and live smoke test verified;
- explicit human approval before merge or deployment.

## Known open engineering questions

- How are entity aliases and alternate spellings represented in the current structured data?
- Can the existing global search/reference resolver be reused without duplicating indexing logic?
- Which curated Threads are editorial examples versus algorithm-generated results?
- Are all index shards complete and reconciled with the current work files?
- Does the result renderer expose the full context around a verse, or only the selected verse?
- How are query timeouts, partial shard failures, and stale cached data represented to readers?
- Which exact records are eligible for account sync, and can the storage owner provide a consistent durable snapshot?


## Candidate implementation update — 19 December 2026

The combined candidate now also:
- Reports the number of additional matching chapters excluded by the two-chapters-per-work limit.
- Reports additional candidate stops excluded by the sixteen-stop display limit.
- Preserves this omission information when a Thread is saved and reopened.
- Marks a result as incomplete when one or more question index shards fail to load, rather than presenting the partial result as a complete search.
- Gives a distinct retry message when every relevant index lookup failed.

These changes improve coverage honesty; they do not add semantic reasoning, contradiction detection, entity resolution, event sequencing, translation comparison, or external-source coverage. The existing method remains bounded lexical retrieval with curated expansions.

The earlier combined CI run 50520717825 passed on commit 3b4af339c9ea99b8e3107300db037a3a0964352b. The additional coverage-disclosure code and its new Playwright regressions were added afterward. Their latest commit is 7792fb183ef774aeeab72b3b0e2b05bdd4de3908; JavaScript syntax was independently checked, but a new full Playwright/CI run has not yet been observed for that exact SHA. Do not treat the earlier green run as validation of these later changes.
