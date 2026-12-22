# Agent operating guide

This file is the current operating contract for coding agents working in this repository. Read it before changing code. When it conflicts with an older note, prefer the current workflows and source files, then verify with CI.

## Project and production

- Project: The Book and Me, a static-first chronological library and reader.
- Production URL: https://thebookandme.com/
- **Cloudflare Pages is the production host.** The production workflow is `.github/workflows/deploy-cloudflare.yml` on `main`. GitHub Pages is retired. Do not restore or enable a GitHub Pages deployment.
- Production deploys only from `main`. Do not merge a pull request, push to `main`, change DNS/Cloudflare settings, or trigger a production deploy unless the user explicitly asks.
- Do not expose, copy, print, or commit secrets, paid-asset keys, account tokens, private user data, or decrypted paid downloads.

## Source-of-truth rules

- Editorial source text and authored research belong under `source/`.
- Generated reader data belongs under `docs/data/` and must be regenerated with `./tools/build.sh`. Never hand-edit generated data to make a test pass.
- Research inputs belong under `source/research/`; generated public research pages/data are built by `tools/build_research.py`.
- Keep the distinction between an artifact, a manuscript witness, a composition, an edition, a translation, a fragment join, and a newly discovered composition. Do not infer novelty from a catalogue gap.
- Cite stable identifiers, physical coordinates, edition references, and source URLs. Mark uncertain readings and restorations as uncertain. Never call an item untranslated or newly discovered without evidence.
- Keep private Threads, account data, sync, storage, audio, payment, and authentication behavior out of unrelated research or layout changes.

## Required verification

Run the narrow tests first, then the full checks:

```bash
python3 -m unittest discover -s tests/python -t tests/python -v
./tools/lint.sh
npm --prefix tests ci
node tests/run.js
```

For generated research changes:

```bash
./tools/build.sh
python3 tools/build_pages.py docs
python3 tools/build_research.py --docs docs
python3 tools/audit_page_value.py docs
python3 tools/audit_indexability.py docs
```

- Commit generated output only when the repository's workflow expects it and the build is deterministic.
- A successful staging build is not a production deploy.
- Browser checks are long-running; do not cancel them just because a newer check starts. Diagnose the actual failing assertion and preserve its intent.
- A green historical run does not validate a newer commit. Verify the exact current PR head SHA and its required checks.

## Current collaboration state (2026-12-21)

- PR #142, `dev/ancient-world-research`: draft research-layer work. Keep it isolated from production and from account/sync changes.
- PR #143, `fix/evidence-explorer-mobile-panel`: separate draft mobile evidence-explorer work. Do not fold it into PR #142 or overwrite its branch.
- PR #142 must not be marked ready or merged until the current-head Python, data, audio, browser, and Cloudflare staging checks have all completed successfully.
- The last known failure on PR #142 was:
  - one stale Python assertion expecting an obsolete novelty phrase;
  - a stale browser navigation count (the current nav has nine links);
  - two Discover narrow-screen horizontal overflow failures.
  Fix the actual causes, then inspect the fresh run's logs and re-run any remaining failures.
- The research branch should retain a clean, reviewable commit history and a concise PR description that accurately states what is complete and what remains unverified.

## Handoff discipline

- Before editing, inspect the current PR head, base, changed files, and latest CI run. Do not rely on old commit IDs from notes.
- Make the smallest safe change that fixes the observed cause. Avoid broad rewrites, dependency additions, and unrelated formatting churn.
- After editing, report exact commit SHA(s), changed files, CI run URL, and pass/fail status. Say “not verified” when no fresh run exists.
- If a test remains red, capture the failing assertion and relevant log lines; do not weaken or delete a meaningful test merely to turn CI green.
- Do not claim a fix, deployment, or merge succeeded until GitHub confirms it.
