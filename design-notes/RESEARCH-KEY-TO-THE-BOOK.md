# The Key to The Book and Me — repository and search-value investigation

**Status:** research memo for the isolated rewrite branch.  
**Scope:** source repository, generated-page architecture, structured study datasets, live homepage, and available historic Search Console snapshot.  
**Important:** this is not a live Search Console URL Inspection report. It does not establish Google's selected canonical, current indexing state, HTTP response headers, or whether Cloudflare caused the earlier visibility loss.

## Executive finding

The defensible differentiator is not “a Bible website with lots of pages.” It is a **source-aware, chronology-and-canon study graph** connecting the printed text, composition chronology, story/event order, theme passages, canon status by named tradition, manuscript witnesses, provenance, validation, and learner recall.

The existing corpus already contains many hard ingredients. The next investment should make them work together around a learner's question, then expose only pages that deliver a meaningful, reviewed answer. This creates genuine project-owned utility and editorial work; it does not guarantee Google indexing or rankings.

## What is already present (verified in branch files)

- **Broad library and provenance:** docs/data/manifest.json documents a chronology-arranged public-domain corpus, source editions, boundaries, and gaps.
- **95 book/canon records:** docs/data/canon.json models Tanakh, Protestant, Catholic, Orthodox, and Ethiopian statuses. Statuses include canon, appendix, and varying positions.
- **Two different orders:** docs/data/story-order.json contains 2,655 chapter placements in narrative/event order and explicitly says this is not composition dating. The chronological work manifest is a different organization.
- **11 question-led theme threads:** docs/data/threads.json traces topics through named passages, verse excerpts and editorial explanations.
- **8 manuscript witnesses:** docs/data/manuscripts.json includes date, find context, holdings, significance, custody and source URLs.
- **33 tradition entries:** docs/data/traditions.json describes tradition-to-canon mappings and editorial notes.
- **Accuracy ledger:** docs/data/findings.json separates verified items, corrections, claims that fail, source-edition gaps, numbering artifacts, editorial questions, and chronology caveats.
- **Geographic index:** docs/data/places/*.json plus docs/data/mentions.json maps named places and chapter/verse mentions, including approximate location labels.
- **Existing chapter-level content:** docs/data/chapter_notes.json has 150 hand-written chapter notes. tools/chapter_intros.json has 164 work introductions and only 3 chapter introductions. This is not proof the other pages are empty: tools/build_pages.py also renders chapter-specific facts from verse counts, place mentions, word distinctiveness, and links. It is a signal to audit real user value page-by-page, not simply count intros.
- **Static HTML architecture:** tools/build_pages.py emits chapter/work HTML, metadata, canonical links, structured breadcrumbs, sitemap and crawl hub. The substantive text is present without JavaScript.
- **Bounded build audit:** tools/audit_indexability.py checks sitemap URL uniqueness, local HTML existence, title/description/canonical presence and consistency, duplicate titles/descriptions, and noindex-in-sitemap. It does not test production HTTP status/redirects/headers, Google-selected canonicals, external duplication, or editorial value.

## Important search/indexing signal

The user's exact analytics snapshot dated 2026-11-29 records Search Console's sitemap submission as accepted with no warnings/errors and **2,850 submitted URLs**, while the sitemap API's indexed URL count field was **0**. That field is not the same as per-URL inspection or a complete statement that the property had zero indexed pages. In the same snapshot, GSC page/query reporting returned some impressions and clicks, proving some search visibility existed during that data range. The older snapshot cannot explain a later drop by itself.

The live homepage currently communicates project features and provenance in crawl-readable text (observed on 2026-12-14). The public sitemap and direct chapter URL could not be inspected using the available web reader in this pass. Production HTTP behavior remains unverified.

## Product thesis: Evidence Trail, not an answer generator

Build one repeatable learner journey:

**Question → primary passages → composition/story context → canon lens → witness/source → competing readings and uncertainty → short recall exercise → learner notes.**

Working feature name: **Evidence Trail**.

A sample question: “How does the idea of resurrection appear across these texts?” The experience should identify exact cited passages and show their text; order them with clear labels (composition date versus story order); display canon context without implying all communities agree; connect manuscript/source data only where documented; separate quotation, dataset fact, source statement, scholarly range, tradition claim and editorial interpretation; let the learner state what they think the passage supports and test recall later; and show a provenance trail with unresolved questions.

This is stronger than a generic AI “Bible summary” because answers are traceable to curated data and visible editorial distinctions. Avoid claiming market-wide uniqueness without comparative research.

## Priority sequence

### P0 — determine whether visibility loss is technical, canonical, or quality-related
Run a production-side audit against sitemap URLs and representative samples:
- status code, redirect chain, final host/protocol, response headers, and HTML body size;
- canonical in raw HTML versus final URL and sitemap URL;
- robots/noindex and robots.txt reachability;
- whether Googlebot receives the same substantive HTML as a normal browser;
- duplicate/near-duplicate body similarity across chapters and alternate URLs;
- internal link reachability and sitemap coverage;
- current Search Console URL Inspection: user-declared canonical vs Google-selected canonical, crawl date, indexing verdict, and rendered HTML across templates.
Do not attribute the decline to Cloudflare without evidence. Compare production host, deployment commit, DNS/proxy configuration, and GSC timelines.

### P1 — implement Evidence Trail using existing data before writing hundreds of essays
Create a small curated collection of high-value question-led pathways using existing theme threads, canon data, manuscript witnesses, chronological metadata, and citations. Each pathway must be human-reviewed, useful, and include an evidence boundary. Provide reader interaction and accessible static fallback. Ground quiz/recall answers in cited passages, not speculative doctrine.

### P2 — indexation eligibility by page purpose
Classify generated pages:
- **Index candidate:** substantive, unique, cited, useful page with clear editorial purpose and accurate metadata.
- **Consolidate:** near-duplicate or overlapping page with a stronger canonical counterpart.
- **Noindex / exclude from sitemap:** utility, personalization, empty, weak, or duplicate page that should not be a search landing page.
Base this on actual page-level audit findings, not blanket rules.

### P3 — strengthen research and maintenance
- Generate an evidence/provenance manifest for each editorial pathway.
- Test broken references, mismatched canon keys, invalid URLs, chronology labels, checkable unsupported claims, and accidental duplication.
- Show last-reviewed status, source edition, editorial review status, and uncertainty.
- Add change-detection tests so routine data updates do not falsely reset every sitemap lastmod.

## What not to do

- Do not mass-generate thousands of thin “unique” paragraphs or rewrite public-domain verses to imitate originality.
- Do not keyword-stuff or promise a ranking/indexation result.
- Do not call an interpretation fact or imply one tradition's canon is universal.
- Do not index every generated utility route by default.
- Do not assume the CDN is at fault merely because the decline coincided with hosting changes.

Google's guidance warns against scaled pages made chiefly to manipulate rankings and recommends useful, original content; canonical signals are hints, not commands. Project value must come from real editorial and learning contribution.

## Decision

The core asset is the **joined-up dataset and transparent editorial method**. Make the next feature turn that asset into an Evidence Trail that teaches learners to inspect a claim, follow citations, compare context, and recall what they learned. In parallel, perform production URL Inspection and response-level diagnostics; only those can distinguish technical indexation faults from Google's quality/canonical selection.

## Sources consulted

- Repository branch rewrite/owned-codebase-seo-recovery — data files and tools/build_pages.py, tools/audit_indexability.py.
- Public homepage observed 2026-12-14: https://thebookandme.com/
- Historic analytics/Search Console snapshot (2026-11-29), available in project Library.
- Google Search Central: [Spam policies](https://developers.google.com/search/docs/essentials/spam-policies), [SEO Starter Guide](https://developers.google.com/search/docs/fundamentals/seo-starter-guide), [Canonicalization](https://developers.google.com/search/docs/crawling-indexing/consolidate-duplicate-urls).


## Additional deployment-path finding (checked after the first memo)

The repository has two distinct production-capable workflows:

- .github/workflows/pages.yml is named “Deploy site to GitHub Pages,” runs on push to main, builds crawlable pages and the offline bundle, then uploads a GitHub Pages artifact and deploys it. It does not execute tools/deploy_cloudflare.py.
- tools/deploy_cloudflare.py independently builds a staging copy and direct-uploads it to Cloudflare Pages. It generates Cloudflare _headers rules including noindex for the project pages.dev host and branch preview hosts; it also uses an _routes.json limited to /api/* for the account Worker.
- Thus a GitHub Pages deployment and a Cloudflare Pages deployment are not interchangeable configuration paths. The actual deployed path, configured custom domain, current branch/commit, canonical host and HTTP response headers must be verified together. If a stale or alternate host is public, test its redirects and canonical/noindex signals. This is a hypothesis to check, not a claim that an alternate host is currently indexed or that Cloudflare caused the visibility drop.
- Generated docs/robots.txt and sitemap files are not committed as ordinary source files (the workflow builds them). Directly fetching their source paths from the repository therefore returns 404; inspect the generated artifact or live response, not repository raw files.

**Most useful next technical check:** compare current live response from the canonical domain, the Cloudflare Pages project domain, any branch preview domain, and the GitHub Pages origin (if enabled). Record status, redirect chain, canonical tag, X-Robots-Tag, robots.txt, and the page's HTML content. Then use Search Console URL Inspection for the same canonical URLs. This can isolate domain/canonical/robots configuration from page-quality selection.


## Sitemap count reconciliation — corrected by a full build (2026-12-15)

The earlier comparison of **2,861 expected vs 2,919 sitemap URLs** was a scope mismatch in the separate reporting formula, not 58 broken or missing pages. The formula counted the base page families but did not include the individual place-page family. At the time of that earlier comparison, the place-page delta was 58.

The current full build has since grown. It reports **2,982 URLs in sitemap.xml**, broken down as:
- 1 home URL
- 174 work pages
- 2,655 chapter pages
- 120 individual place pages
- 11 curated Thread pages
- 1 podcast XML feed
- 20 other pages

That is **2,981 HTML URLs plus one XML feed**. The report now derives its totals from the exact URL list written to sitemap.xml, not from a separate hard-coded formula. The current sitemap/indexability audit reports **zero issues**. The XML podcast feed is checked for existence but correctly excluded from HTML-only title/description/canonical checks.

The number 58 was therefore a point-in-time delta, not the current place-page count. The current count is 120 place pages. Do not compare a sitemap URL count directly with an HTML-only page count without accounting for feeds and the extra page families.

## Search Console coverage export (uploaded 2026-12-14; analyzed 2026-12-15)

The user's December 14 Search Console exports materially change the diagnosis. This is a real indexing collapse, not merely a discrepancy between two page counters.

### What the exports say

- The Coverage chart reports **1,362 indexed pages on 2026-10-22**. It falls to **501 on 2026-10-23**, **69 on 2026-11-06**, **17 on 2026-11-09**, **11 on 2026-11-16**, and **6 on 2026-12-10**.
- On 2026-12-10, the same chart reports **2,849 not indexed** and **6 indexed**.
- The issue summary breaks the not-indexed set into **1,361 “Crawled — currently not indexed”**, **1,485 “Discovered — currently not indexed”**, and **3 “Page with redirect”**.
- The crawled-not-indexed validation export contains 1,361 URLs: **627 Failed** and **734 Pending**. It does not include the underlying reason for each failed URL.
- The crawled-not-indexed URL sample is dominated by reader pages: 1,192 chapter URLs and 164 work URLs, plus five other pages. The export's URL table is capped at 1,000 rows, so it is not a complete per-URL list.
- The discovered-not-indexed export contains 1,000 rows, all with the export's 1969-12-31 last-crawled sentinel. That is not a real crawl date; it means the exported rows have no recorded crawl date. The issue chart says the full bucket is 1,485 pages. The sample is mostly chapter URLs and includes 10 curated Thread URLs.
- The Search performance export covers 2026-09-13 through 2026-12-12. Its daily chart totals **43 clicks and 1,190 impressions**; its Pages export totals 43 clicks and 1,228 impressions across 358 page rows (the report surfaces can differ slightly). The daily chart has effectively no impressions after early November. The top page is the Book of the Watchers reader with 6 clicks, 50 impressions and average position 5.82. Some individual pages had strong positions before the collapse.

### What this means — and what it does not mean

This is not explained by the 58-page sitemap-reporting mismatch fixed above. Google is explicitly reporting two different states: pages it crawled but did not index, and pages it discovered but has not crawled. The issue labels are not a noindex or robots-blocking diagnosis. “Crawled — currently not indexed” means Google fetched the page but did not choose to index it; “Discovered — currently not indexed” means it knows the URL but has not crawled it yet. These labels alone do not prove why Google made those decisions.

The pattern points to a broad index-selection problem concentrated in the /read/ corpus, with crawl backlog also present. Public-domain source text is valuable, but chapter pages need visible, original study value beyond a text copy: accurate context, evidence-linked notes, transparent chronology, canon distinctions, manuscript/source references where applicable, and helpful navigation. This is a reason to audit the actual rendered templates and sampled URLs, not to mass-generate commentary or blindly noindex the library.

The indexed-page fall begins on 2026-10-23, before the account system was deployed to production on 2026-10-25. That rules out the account launch as the cause of the start of the drop, but does not rule out a hosting, DNS, canonical, content, or other deployment change around October 22–23. The exports do not establish Cloudflare as the cause.

### Next diagnostic actions

1. In Search Console URL Inspection, compare at least five URLs from each state: currently indexed, crawled-not-indexed, discovered-not-indexed, and the three redirects. Record the Google-selected canonical, user-declared canonical, last crawl, fetch result, robots/noindex, and rendered HTML.
2. Compare those exact URLs against live response status, redirect chain, final host, canonical tag, X-Robots-Tag, robots.txt and HTML body on the canonical domain and any active alternate host.
3. Run a page-value audit across representative work and chapter templates. Measure authored chapter notes, source citations, cross-links, original contextual explanation and repeated boilerplate separately from the public-domain verse text.
4. Use the evidence to decide which pages should be improved, consolidated, or excluded. Do not mass-noindex all chapters or rewrite the source text.
5. Recheck the sitemap submission and the 3 redirect URLs. The current exports do not expose the redirect URL list or the per-URL reason behind the 627 failed validation rows.

The production HTTP checks remain blocked in this environment: direct DNS resolution of the public domain and the guessed Pages host failed, and the web reader could not retrieve the sitemap/robots endpoints. This is a tooling/network limitation, not evidence that the site is down.


## Generated page-value audit (2026-12-15)

The full generated-site audit covered **2,829 reader pages** (174 work pages and 2,655 chapter pages):
- 153 chapter pages have an authored chapter introduction; 2,502 do not.
- All 2,655 chapter pages have a chronology-context block (median 70 words).
- All 2,655 chapter pages have the separate library-frame context block (median 85 words).
- The local generated HTML has zero reader pages missing an H1 or canonical, and zero reader pages with a generated noindex meta tag.
- The sitemap audit reports zero issues across all 2,982 sitemap URLs.

These are generated-HTML checks, not live HTTP header checks or Google URL Inspection results. The 153 authored introductions are 150 chapter notes plus three separate chapter introductions. The two generated context blocks are data-derived; they are not equivalent to human-written commentary. The page audit deliberately reports these separately.

The Search Console pages with the most clicks already include several pages with authored chapter notes or work introductions (for example, Testament of Benjamin 9, Testament of Naphtali 5 and 2, Ignatius to the Magnesians 6, and 1 Enoch work pages). This means low authored-intro coverage across the whole corpus is a quality-distribution gap, but it does not by itself explain the indexing collapse. Do not bulk-generate notes for every chapter.

## Search intent and mobile signals

The 3-month Search Console query export includes low-volume but concrete topics: “1 Enoch 37–71” (10 impressions), “Book of the Watchers” (6), “Psalm 151” (6), “Noachic Fragment” (2), and “Song of the Sea Exodus” (2). The top clicked reader pages include the Book of the Watchers and chapters in the Testaments of Benjamin and Naphtali and Ignatius' letters. Treat these as a small evidence-based editorial queue, not a forecast of traffic.

The device export shows 29 clicks from mobile (569 impressions) and 11 from desktop (608 impressions), with three tablet clicks (13 impressions). Mobile is therefore a priority for the question-builder and reading workflow, although the sample is small.

## Google update timing and public-site verification

Google's public Search Status Dashboard shows no reported crawling/indexing incident matching the October 23 collapse. The September 2026 spam update ended October 8; the November 2026 core update began November 10, after the initial October 23 indexed-page fall. This does not identify the cause; it only means there is no documented Google crawling/indexing outage that explains the first drop.

The live homepage, Threads hub, a curated Thread detail page, and Genesis 1 are readable through the web reader. The web reader could not retrieve sitemap.xml or robots.txt; that is not proof those endpoints return an HTTP error. Direct production status/redirect/header checks and Google-selected canonical inspection remain outstanding.

## Latest implementation verification

The draft now includes:
- a private Ask a Question → Build my Thread v1 that searches the existing chapter index, shows quoted passages, source-edition labels, chronology bands, and matched terms, and limits repetition across works;
- local private Thread saving, notes, deletion, backup/restore, and optional cross-device sync through the existing email-link account system;
- sitemap count reconciliation, unique work descriptions, an XML-feed-aware indexability audit, and generated page-value measurement.

On the latest CI run, unit tests/lint, data verification, page-value and sitemap/indexability audits, and audio checks passed. The browser suite had not completed at the time of this memo update. No production merge or deployment has been performed.
