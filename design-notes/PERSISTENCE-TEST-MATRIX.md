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
| P-10 | IndexedDB opens slowly while user writes | Newer user write wins; startup hydration cannot overwrite it | New delayed-open browser regression added in PR #128; verifies live state and IndexedDB recovery after localStorage removal | Pending CI |
| P-11 | Delete while IndexedDB startup is pending | Deleted value cannot be resurrected by a stale cache | New delayed-open draft-deletion browser regression added in PR #128 | Pending CI |
| P-12 | Signed-in account sync, localStorage-backed saved item | Saved item is uploaded and converges across devices | `tests/accounts.test.js` | Covered |
| P-13 | Signed-in account sync, IndexedDB-only saved item | Same durable item is uploaded; sync must not silently omit it | End-to-end regression added in PR #128; forces localStorage quota and checks the server item | Pending CI |
| P-14 | Remote update arrives while IndexedDB cache is populated | Reader and cache agree after the update and reload | End-to-end regression added in PR #128; forces the receiving device's localStorage write to fail and checks the reader snapshot | Pending CI |
| P-15 | Sign out / account deletion | Local browser data remains; server-side copy is removed as requested | `tests/accounts.test.js` | Covered |
| P-16 | Private question Threads on the clean review branch | Threads remain local-first, included in user backup, and excluded from account sync | `tests/question-threads.test.js` plus PR #128 account-sync negative test for private Threads | Pending CI |
| P-17 | Recent searches, audio position, transient UI state | Never enter the account-sync payload | `tests/accounts.test.js` checks selected exclusions | Partial |
| P-18 | Oversized item / collection cap | User is told what is skipped or removed; no false save confirmation | `tests/keeping.test.js` and `tests/accounts.test.js` verify the visible warning and preservation of the last good server copy | Covered |
| P-19 | IndexedDB open takes longer than the old 1.5-second UI fallback | Account sync must wait for actual hydration; UI fallback must not release a partial sync snapshot | New 1.9-second delayed-open regression in `tests/keeping.test.js` | Pending CI |
| P-20 | Remote account data cannot be written locally | Sync cursor must not advance; next sync must retry the same remote change | New forced-storage-failure regression in `tests/accounts.test.js` | Pending CI |
| P-21 | localStorage refuses a write while IndexedDB is still opening | The temporary in-memory queue is flushed to IndexedDB after it becomes writable and survives reload | New combined quota + 1.9-second startup regression in `tests/keeping.test.js` | Pending CI |
| P-22 | Saved or diary data is corrupt or unreadable locally | Account sync must preserve the last good server copy rather than sending a deletion tombstone | New invalid-snapshot regression in `tests/accounts.test.js` | Pending CI |
| P-23 | Two devices edit the same item with an equal client timestamp | Both devices converge to the value the server accepted first | New same-millisecond conflict regression in `tests/accounts.test.js` | Pending CI |

## Proposed shared storage contract (PR #128)

The reader now owns a narrow `window.TheBookStorage` interface for account sync:

- `syncSnapshot()` reads saved items, diary entries, last reading place, and the explicit settings allowlist through the reader's storage wrapper. It does not expose private Threads, drafts, recent searches, audio position, UI state, or corrupt-data quarantine.
- `syncWrite(values)` accepts only those storage keys and writes through the same wrapper, so remote changes refresh the IndexedDB mirror instead of bypassing it.
- Successful writes emit a storage-owner event. This catches durable IndexedDB-only writes that do not produce a localStorage event.

PR #128 adds P-10 and P-11 delayed-startup race regressions, P-13 and P-14 end-to-end sync regressions, an explicit private-Thread sync exclusion assertion, P-19 for startup longer than the former timeout, P-20 for retrying remote changes after a failed local write, P-21 for preserving queued writes when IndexedDB becomes available late, P-22 for preventing corrupt local data from deleting the server copy, and P-23 for deterministic equal-timestamp convergence. Their status remains pending until the full CI run is green; this note does not authorize merge or deployment.

## Confirmed account-sync mismatch

The reader storage wrapper and account-sync adapter currently have different read paths:

1. The reader's storage wrapper can return a durable record from its IndexedDB cache when localStorage has no copy.
2. The sync adapter's `currentItems()` reads raw localStorage through its own `get()` helper.
3. The sync adapter's `scan()` only queues items returned by `currentItems()`.

Therefore, a saved verse or diary record that exists only in IndexedDB can remain visible to the reader but be absent from the account-sync upload. The new P-13 browser regression creates this exact state and checks the server-side in-memory account store after a real sign-in and sync.

This is a confirmed code-path defect. It is not yet a confirmed data-loss event: the local IndexedDB record remains on the device. The defect is that the advertised cross-device copy can be silently incomplete.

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
