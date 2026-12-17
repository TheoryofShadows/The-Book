# The Book and Me — Original Codebase Rewrite Plan

## Objective

Rebuild the site's application and publishing infrastructure as an original, maintainable project-owned implementation. Preserve the site's established URLs, reader content, factual/source data, and public features unless an explicit migration decision says otherwise. Avoid an unreviewed production deployment.

## Guiding rules

- Original application code, visual system, copy, component design, tests, and operational tooling.
- Keep public-domain texts and third-party/source datasets clearly distinguished from authored code and editorial work; retain attribution and licensing notices.
- URL compatibility is a hard constraint: existing `/read/{work}/{chapter}/` URLs must not be casually changed.
- Server-rendered/static HTML is the default for indexable content. Google should receive useful content, a unique title/description, canonical, and links without needing client-side execution.
- Do not add thin chapter pages solely to increase indexable URL count. Establish content usefulness and indexing eligibility with tests and an audit.
- Test changes on a preview branch/build before asking to deploy. Main/live are not to be overwritten by this plan.

## Workstreams

### 1. Inventory and baseline
- Map all entry points, generated assets, routes, APIs, build steps, deploy paths, account/Stripe integrations, audio/video, maps, search, offline behavior, tests, and data sources.
- Record route and feature baselines and establish reproducible build/test commands.
- Identify overlapping deployment pathways (Cloudflare Pages and GitHub Pages workflow) and decide which is authoritative after examining live DNS/hosting configuration.

### 2. SEO/indexing reliability
- Audit generated HTML and route responses for HTTP status, redirect chains, robots directives/headers, canonical consistency, sitemap inclusion, hreflang if present, and internal-link reachability.
- Add automated production-like checks for representative routes, including Acts 10 and other chapters, plus hubs.
- Make sitemap output reflect eligible, canonical, successfully generated pages; avoid stale sitemap/lastmod signals.
- Add checks for accidental noindex, canonical to wrong host, duplicate title/description patterns, empty content, and server error pages.
- Use GSC exports as evidence, while explicitly separating observed data from hypotheses.

### 3. Original application architecture
- Refactor into clear modules with explicit boundaries: page rendering, routing, data access, UI components/styles, search/index, user features, and integration adapters.
- Replace brittle or duplicated implementation with documented, testable components.
- Keep sensitive account/payment logic isolated; never commit secrets or credentials.
- Preserve accessibility, responsive/mobile layout, performance, security headers, and offline support.

### 4. Original design system and site presentation
- Develop a consistent project-specific type, spacing, color, component, and interaction system.
- Rework homepage, library/work hubs, chapter reader, guides, place pages, search, and support/purchase pages cohesively.
- Maintain semantic HTML, keyboard access, reduced-motion support, and readable layouts.

### 5. Content and monetization
- Keep Bible/public-domain text and sourced material provenance separate from original editorial notes.
- Improve high-value hubs and original explanations before deciding whether low-value chapter URLs should be consolidated or noindexed.
- Preserve Stripe/support flows and validate prices, product objects, checkout links, and purchase display end-to-end.

### 6. Verification and release
- Run lint, unit/integration/browser checks, static build, link/route audit, and HTML/SEO checks.
- Build preview artifacts and report changed files, risks, test outcomes, and remaining questions.
- Open a reviewable pull request. No merge or production deploy without explicit approval.

## Initial investigation targets

- `tools/build_pages.py`: generated chapter/page templates and metadata.
- `tools/deploy_cloudflare.py`, `.github/workflows/pages.yml`: deployment-path behavior.
- `tests/crawlable.test.js`, `tests/python/test_sitemap.py`, `tests/python/test_headers.py`: coverage gaps for live SEO/indexability.
- GSC Coverage Drilldown dated 2026-12-14: chapter URLs dominate the supplied samples; compare the shared page output and response behavior before asserting a cause.

## Completion criteria

- Existing important URLs resolve without unexpected redirects or 404s.
- Representative indexable pages deliver crawlable, meaningful HTML and self-consistent canonicals/robots/sitemaps.
- Feature parity for approved site functions; no silent loss of user data or account integrations.
- Tests and build pass; preview is reviewed; production release remains user-controlled.
