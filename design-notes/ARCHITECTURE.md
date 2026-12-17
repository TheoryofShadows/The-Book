# The Book and Me — Architecture Baseline and Target

**Status:** Architecture decision record, first pass  
**Scope:** Reader, study features, generated publishing pipeline, browser persistence, and optional server integrations  
**Release rule:** This document does not authorize a merge or production deployment.

## 1. Purpose

The Book and Me is a source-backed digital library and study tool. Its architecture must protect the integrity of the source texts, make study claims traceable, preserve readers' work, and publish useful pages without requiring client-side JavaScript for basic reading or search discovery.

The goal is not to replace a working system with a fashionable framework. The goal is to make the existing system easier to reason about, test, change, and operate, in small reversible steps.

## 2. Current system — observed in the repository

### Public reading and publishing

- The public site is a static-first application. The browser reader is a hash-routed single-page application in `docs/assets/app.js`.
- The reader obtains structured JSON from `docs/data/`; the standalone build can inline data through `window.__BOOK__`.
- Source texts and editorial inputs are held outside the generated reader data. Build scripts under `tools/` produce the reader data and generated HTML.
- `tools/build_pages.py` creates crawlable work, chapter, and hub pages. Those pages are intended to contain the text in HTML before JavaScript runs.
- `tools/build_study_data.py` creates per-work chapter-introduction shards from authored study data.
- The client application is currently a single large file (approximately 511 KB / 11,500 lines in the reviewed branch). It contains routing, rendering, reader behavior, search, study Threads, settings, persistence, audio, maps, and other interactions.

### Browser persistence

- `docs/assets/app.js` owns a storage wrapper over the `thebook:` namespace.
- The current wrapper uses localStorage, an asynchronous IndexedDB cache/fallback, and in-memory fallback behavior. These mechanisms have different timing and durability properties.
- The new private question Threads are deliberately treated as localStorage-only in the current review branch. This is an explicit exception to the general storage fallback behavior and must remain covered by lifecycle tests.
- Optional account synchronization is implemented separately in `docs/assets/sync.js`. It observes localStorage writes and synchronizes an allowlist of saved verses, diary entries, reading position, and selected settings. Private question Threads are not in that allowlist.
- The server-side account/API handler is currently concentrated in `worker/worker.js`. It handles multiple concerns, including authentication, item sync, email subscriptions, and Stripe webhooks.

### Quality gates

The repository has Python unit/audit tests, JavaScript linting, and Playwright browser tests. The pull-request workflow separates build/unit checks, source-data validation, external audio availability, and browser behavior.

## 3. Architectural risks to address

These are risks visible in the code organization, not claims that every related feature is currently broken.

1. **Large client-side change surface.** A change to a 511 KB application file can affect unrelated reader features and makes ownership boundaries difficult to review.
2. **Persistence has multiple timing and failure modes.** localStorage, IndexedDB, and memory do not have identical semantics. A caller must know whether a write is durable, temporary, or failed; asynchronous restoration must never overwrite newer user input.
3. **The storage wrapper and account sync both observe browser storage.** This coupling needs explicit contracts and tests so that synchronization cannot accidentally capture private or unsupported data.
4. **The Worker combines several server domains.** Authentication, personal-data sync, mailing-list operations, and payments have different threat models and should have clear internal boundaries even if deployed as one Worker.
5. **Generated data needs explicit provenance.** Authored notes, source text, derived indexes, and generated pages must remain distinguishable so a rebuild is reproducible and editorial claims can be traced.

## 4. Target logical boundaries

Keep the static-first deployment. Introduce boundaries incrementally inside the existing technology stack.

| Boundary | Owns | Must not own |
| --- | --- | --- |
| Source corpus and editorial records | Original source files, provenance, licensing, authored notes, accuracy findings | Browser state or deployment secrets |
| Build and validation pipeline | Deterministic transforms, schema checks, audits, generated JSON and HTML | Runtime user data |
| Published data access | Loading and validating manifest, works, chapters, study evidence, maps, and indexes | Mutating source records |
| Reader domain | Reading order, passage identity, references, chronology display, reader state transitions | Network credentials or payment logic |
| Study domain | Question parsing, literal matching, related-term retrieval, Thread construction, evidence labels | Invented source claims or hidden interpretation |
| UI and routing | URL-to-view mapping, accessible components, rendering and interaction | Persistence policy or domain truth |
| Browser persistence | Versioned local records, backup/restore, quota/error handling, explicit durability results | Account identity or server authorization |
| Account sync adapter | Explicit allowlist of records, conflict/deletion protocol, authenticated API calls | Private Threads, search history, or unapproved personal data |
| Worker API domains | Auth/session, sync, subscriptions, payments, each with independent validation and tests | Static reader rendering or source-corpus edits |
| Release and operations | Build artifact, preview, deployment, smoke checks, rollback evidence | Silent production changes |

These are logical boundaries first. They do not require an immediate move into many files or a framework migration.

## 5. Non-negotiable data and behavior contracts

### Source truth

- Source texts and editorial inputs are authoritative. Generated JSON and HTML are disposable build outputs.
- Every generated record must be reproducible from tracked inputs and a documented build command.
- A source quotation must retain a stable work/chapter/verse reference.
- Literal matches, related retrieval vocabulary, scholarly dating, and interpretation must remain separate concepts in both data and UI.
- Unknown or disputed facts remain explicitly unknown or disputed; the software must not fill gaps with plausible-sounding claims.

### Browser data

- Every stored data class must declare its owner, key/schema, privacy level, durability promise, backup behavior, and sync eligibility.
- A successful save confirmation may appear only after the declared persistence contract has succeeded.
- A failed write must preserve the user's unsaved input and must not display success.
- A stale asynchronous read must never overwrite a newer write.
- Deletion must remove all copies that the data class says it owns, including caches and sync tombstones where applicable.
- Private question Threads remain local-only unless a separate, explicit product/privacy decision changes that rule. They are not account-sync data.

### Server and privacy

- Account sync is opt-in. Anonymous reading must not require an account request or session cookie.
- The sync allowlist is explicit and deny-by-default. New data classes are not synced automatically.
- Payment events, account identity, personal notes, and mailing-list subscriptions are separate data domains with separate retention and access rules.
- Secrets are deployment configuration, never repository content.
- Every state-changing API route validates method, origin, content type, payload size, schema, authentication, and rate limits as appropriate.

### Publishing and release

- Static HTML remains useful with JavaScript disabled or unavailable.
- Canonical URLs, redirects, robots directives, and sitemap entries must be generated from one documented site configuration.
- A preview must be testable without changing production.
- No merge or production deployment occurs without the owner's explicit approval.

## 6. Incremental implementation sequence

Do not perform a big-bang rewrite. Each step must have a bounded diff and tests that prove behavior is preserved.

1. **Baseline and contracts (this step).** Record the current system, target boundaries, privacy/durability contracts, and existing verification gates. No user-facing feature changes.
2. **Persistence contract.** Inventory every key used through the storage wrapper and account sync. Assign owner, schema, privacy, durability, backup, and sync eligibility. Then write focused tests for save, reload, delete, quota failure, corrupt data, IndexedDB startup races, and account-sync exclusion.
3. **Study domain isolation.** Extract pure question normalization, literal matching, related-term expansion, evidence ranking, and Thread serialization from DOM rendering. Keep output byte/behavior-compatible where possible and add fixture-based tests.
4. **Reader/UI seams.** Separate route dispatch, data loading, and reusable rendering helpers from feature-specific view code. Extract one feature at a time; do not reformat the whole application.
5. **Worker domain seams.** Separate or clearly isolate auth/session, sync, subscriptions, and payment handlers with independent schemas and tests. Keep deployed routes and response contracts stable.
6. **Build and release hardening.** Add end-to-end checks for generated pages, schema compatibility, representative routes, privacy boundaries, performance budgets, and preview/production separation.

A step is complete only when its code, tests, and documented behavior agree. A passing test suite is necessary but not sufficient if tests do not exercise the real user journey.

## 7. Definition of done for Step 1

- Current architecture has been inspected and recorded.
- Target ownership boundaries and data/privacy invariants are explicit.
- No production code, deployment configuration, DNS, or hosting behavior is changed by this document.
- The next step is a persistence inventory, not a new feature or broad refactor.
