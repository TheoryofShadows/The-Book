# The Book and Me — Persistence Test Matrix

**Status:** Test plan and current evidence, 19 December 2026  
**Scope:** Browser storage, IndexedDB fallback, backup/restore, optional account sync, and privacy boundaries.  
**Release rule:** This matrix does not authorize a merge or deployment.

## Test matrix

| ID | Scenario | Required result | Existing coverage / evidence | Status |
|---|---|---|---|---|
| P-01 | Save a verse and reload | Saved item and note remain available | `tests/keeping.test.js` | Covered |
| P-02 | Remove a saved item and reload | Removed item stays removed | `tests/keeping.test.js` | Covered |
| P-03 | Migrate legacy bookmarks | New format is written without destroying the old copy on failure | `tests/keeping.test.js` | Covered |
| P-04 | localStorage and IndexedDB both unavailable | Save is not reported as durable; user receives a warning | `tests/keeping.test.js` | Covered |
| P-05 | localStorage refuses a write; IndexedDB works | Durable record is retained in IndexedDB and remains readable | `tests/keeping.test.js` exercises localStorage-only eviction recovery; quota-write path needs its own assertion | Partial |
| P-06 | localStorage item is cleared after a successful save | IndexedDB mirror restores the item after reload | `tests/keeping.test.js` | Covered |
| P-07 | Both browser stores are cleared | Reader shows no saved items; explicit backup restores them | `tests/keeping.test.js` | Covered |
| P-08 | Backup/restore v3 | Saved items, diary and private question Threads restore without duplicates | `tests/keeping.test.js`, `tests/diary.test.js` | Covered |
| P-09 | Corrupt stored JSON | Bad data is quarantined; reader remains usable | `tests/keeping.test.js` includes a corrupt-JSON quarantine and reader-usability assertion | Covered |
| P-10 | IndexedDB opens slowly while user writes | Newer user write wins; startup hydration cannot overwrite it | New delayed-open browser regression added in PR #128; verifies live state and IndexedDB recovery after localStorage removal | Passed in combined PR #129 CI run `50520717825` |
| P-11 | Delete while IndexedDB startup is pending | Deleted value cannot be resurrected by a stale cache | New delayed-open draft-deletion browser regression added in PR #128 | Passed in combined PR #129 CI run `50520717825` |
| P-12 | Signed-in account sync, localStorage-backed saved item | Saved item is uploaded and converges across devices | `tests/accounts.test.js` | Covered |
| P-13 | Signed-in account sync, IndexedDB-only saved item | Same durable item is uploaded; sync must not silently omit it | End-to-end regression added in PR #128; forces localStorage quota and checks the server item | Passed in combined PR #129 CI run `50520717825` |
| P-14 | Remote update arrives while IndexedDB cache is populated | Reader and cache agree after the update and reload | End-to-end regression added in PR #128; forces the receiving device's localStorage write to fail and checks the reader snapshot | Passed in combined PR #129 CI run `50520717825` |
| P-15 | Sign out / account deletion | Local browser data remains; server-side copy is removed as requested | `tests/accounts.test.js` | Covered |
| P-16 | Private question Threads on the clean review branch | Threads remain local-first, included in user backup, and excluded from account sync | `tests/question-threads.test.js` plus PR #128 account-sync negative test for private Threads | Passed in combined PR #129 CI run `50520717825` |
| P-17 | Recent searches, audio position, transient UI state | Never enter the account-sync payload | `tests/accounts.test.js` checks selected exclusions | Partial |
| P-18 | Oversized item / collection cap | User is told what is skipped or removed; no false save confirmation | `tests/keeping.test.js` and `tests/accounts.test.js` verify the visible warning and preservation of the last good server copy | Covered |
| P-19 | IndexedDB open takes longer than the old 1.5-second UI fallback | Account sync must wait for actual hydration; UI fallback must not release a partial sync snapshot | New 1.9-second delayed-open regression in `tests/keeping.test.js` | Passed in combined PR #129 CI run `50520717825` |
| P-20 | Remote account data cannot be written locally | Sync cursor must not advance; next sync must retry the same remote change | New forced-storage-failure regression in `tests/accounts.test.js` | Passed in combined PR #129 CI run `50520717825` |
| P-21 | localStorage refuses a write while IndexedDB is still opening | The temporary in-memory queue is flushed to IndexedDB after it becomes writable and survives reload | New combined quota + 1.9-second startup regression in `tests/keeping.test.js` | Passed in combined PR #129 CI run `50520717825` |
| P-22 | Saved or diary data is corrupt or unreadable locally | Account sync must preserve the last good server copy rather than sending a deletion tombstone | New invalid-snapshot regression in `tests/accounts.test.js` | Passed in combined PR #129 CI run `50520717825` |
| P-23 | Two devices edit the same item with an equal client timestamp | Both devices converge to the value the server accepted first | New same-millisecond conflict regression in `tests/accounts.test.js` | Passed in combined PR #129 CI run `50520717825` |

## Implemented shared storage contract in the PR #129 candidate (originated in PR #128)

The reader now owns a narrow `window.TheBookStorage` interface for account sync:

- `syncSnapshot()` reads saved items, diary entries, last reading place, and the explicit settings allowlist through the reader's storage wrapper. It does not expose private Threads, drafts, recent searches, audio position, UI state, or corrupt-data quarantine.
- `syncWrite(values)` accepts only those storage keys and writes through the same wrapper, so remote changes refresh the IndexedDB mirror instead of bypassing it.
- Successful writes emit a storage-owner event. This catches durable IndexedDB-only writes that do not produce a localStorage event.

PR #128 adds P-10 and P-11 delayed-startup race regressions, P-13 and P-14 end-to-end sync regressions, an explicit private-Thread sync exclusion assertion, P-19 for startup longer than the former timeout, P-20 for retrying remote changes after a failed local write, P-21 for preserving queued writes when IndexedDB becomes available late, P-22 for preventing corrupt local data from deleting the server copy, and P-23 for deterministic equal-timestamp convergence. All listed PR #128 regressions passed in the combined PR #129 CI run `50520717825` on commit `3b4af339c9ea99b8e3107300db037a3a0964352b`. This is automated evidence, not a substitute for a real signed-in two-device test or explicit release approval.

## Account-sync mismatch and candidate fix

The earlier adapter read raw localStorage and could miss records available only through IndexedDB. The PR #129 candidate changes `currentItems()` to consume `window.TheBookStorage.syncSnapshot()`, and remote writes go through `syncWrite()`. The P-13 end-to-end regression now verifies the IndexedDB-only item reaches the test server. The combined CI run passed this regression.

This is evidence that the candidate fixes the reproduced code path. It is not yet proof of successful sync on two real signed-in devices, nor proof about every account/server configuration.

## Branch and privacy boundaries

- PR #122 (`work/study-features-clean-review`) contains the clean study-feature branch and keeps `docs/assets/sync.js`, `worker/worker.js`, and account tests out of that review.
- PR #120 (`rewrite/owned-codebase-seo-recovery`) contains the account adapter and end-to-end account tests. P-13 is added there so the real adapter and Worker test harness are exercised together.
- On the clean PR #122 branch, private question Threads are local-first and excluded from account sync. Do not broaden the sync allowlist as part of fixing P-13.
- The adapter must consume a shared, explicit durable snapshot for sync-eligible records. It must not gain access to every IndexedDB key or private/local-only data by default.

## Exit criteria before changing the implementation

1. P-13 fails for the intended reason: the reader has the record in IndexedDB, localStorage lacks it, and the server receives no corresponding `saved:<id>` item.
2. P-13 is changed to pass only after a shared snapshot contract is implemented and the same end-to-end test proves upload.
3. P-10 and P-11 delayed-startup race tests are now added alongside the hydration/tombstone safeguards; both must pass in CI.
4. Add P-14 to verify remote writes update both the reader-visible source and any IndexedDB cache.
5. Keep P-16 private Thread exclusion explicit on the clean review branch.
6. Run all Python, lint, and Playwright checks; report each workflow job's result. No merge or production deployment without explicit approval.
