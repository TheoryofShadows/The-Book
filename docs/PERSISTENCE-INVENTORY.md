# The Book and Me — Browser Persistence Inventory

**Reviewed branch:** `work/study-features-clean-review`  
**Review date:** 2026-12-15  
**Status:** Inventory and risk assessment; no persistence behavior changed by this document.  
**Privacy rule:** This inventory documents data classes and intended behavior. It does not authorize expanding account sync or changing retention.

## 1. Storage implementation observed

The reader's storage wrapper is in `docs/assets/app.js`.

- Namespace: `thebook:` in browser localStorage.
- Primary read/write path: synchronous localStorage.
- Secondary store: IndexedDB database `thebook`, object store `kv`.
- Temporary fallback: in-memory object for the current tab.
- Startup: IndexedDB opens asynchronously; the code waits up to 1.5 seconds before resolving startup readiness.
- Corrupt JSON is copied under `corrupt:<key>` where possible before the original is replaced or ignored.
- `store.set` returns a boolean. A true result means the value was written to localStorage or accepted by IndexedDB fallback; a memory-only write returns false.
- The `DURABLE` allowlist currently mirrors `saved`, `diary`, `diary-copy`, `diary-draft*`, and `schema` into IndexedDB.
- `question-threads` is deliberately localStorage-only. Reads bypass the IndexedDB cache; writes remove any IndexedDB copy.

This is a layered recovery mechanism, not a transactional database. localStorage and IndexedDB can temporarily disagree, and writes to IndexedDB are asynchronous.

## 2. User data and settings

| Key / family | Purpose and owner | Privacy | IndexedDB | Account sync | Backup / recovery |
| --- | --- | --- | --- | --- | --- |
| `saved` | Saved verses/chapters and reader-authored notes; reader feature | Personal | Yes | Yes, itemized as `saved:<id>` | JSON backup; IndexedDB mirror; cap 500 |
| `diary` | Reader-authored diary entries | Highly personal | Yes | Yes, itemized as `diary:<id>` | JSON and plain-text export; shadow copy; cap 1,000 |
| `diary-copy` | Secondary copy of diary | Highly personal duplicate | Yes | Not independently; sync writes it alongside `diary` | Recovery fallback for `diary` |
| `diary-draft*` | Unsubmitted diary form text; optional chapter-specific suffix | Highly personal | Yes | No | Local draft only |
| `question-threads` | Saved question investigations and private reflection notes | Highly personal | **No — localStorage only by design** | **No** | Included in version 3 JSON backup; cap 100 Threads; individual Thread save size check 30 KB |
| `last` | Last reading location | Personal activity | No | Yes | Account export/sync |
| `theme` | Appearance choice | Preference | No | Yes | Account export/sync |
| `verse-per-line`, `reader-size` | Reader display choices | Preference | No | Yes | Account export/sync |
| `listen-rate`, `listen-pace`, `listen-continue` | Audio playback preferences | Preference | No | Yes | Account export/sync |
| `contents-mode`, `timeline-mode`, `mark-canon` | Library navigation / canon display preferences | Preference | No | Yes | Account export/sync |
| `listen-at`, `listen-voice` | Audio position and voice selection | Personal preference / activity | No | No | Local only |
| `reading-order` | Written-order vs story-order reader preference | Preference | No | No | Local only |
| `recent-searches` | Recent search terms | Potentially sensitive interest/activity | No | No | Local only; intentionally excluded from sync |
| `era:<id>`, `story-era:<id>` | Expanded/collapsed timeline sections | UI state | No | No | Local only |
| `chapters-open`, `positions-open`, `player-folded` | Reader panel open/closed state | UI state | No | No | Local only |
| `mark-terms` | Lexicon display toggle | Preference | No | No | Local only |
| `tour`, `tour-check`, `tour-views`, `intro` | Onboarding / introduction state | UI state | No | No | Local only |
| `diary-exported` | Date of last diary backup | Backup bookkeeping | No | No | Local only |
| `schema` | Local data schema version (currently 2) | Technical metadata | Yes | No | Migration marker |
| `listen-voice-reset` | One-time migration marker for a past audio-voice bug | Technical metadata | No | No | Local only |
| `account` | Signed-in account email marker | Account identifier | No | No | Removed on local sign-out; server account is separate |
| `sync` | Sync cursor, per-item timestamps/hashes, pending queue | Sensitive technical metadata | No | No | Rebuilt/reset on sign-out; not reader-content backup |
| `account-prompt` | Dismissal of optional account prompt | Preference | No | No | Local only |
| `corrupt:<key>` | Quarantined raw JSON that failed parsing | May contain the original personal data | Not on the normal durable allowlist; quarantine also attempts an IndexedDB copy | No | Manual recovery; must not be silently discarded |
| `bookmarks` | Legacy pre-`saved` bookmark format | Personal | No | No | Migration source; only clear after successful migration |

The key inventory was derived from literal and dynamic `store.get/set/remove` calls in `app.js`, plus the account-sync adapter. Some keys are created through computed names, so the family rows above are intentional.

## 3. Account-sync allowlist observed

`docs/assets/sync.js` currently sends only:

- Saved records: `saved:<id>`
- Diary records: `diary:<id>`
- Last reading location: `last`
- The explicit setting list: `theme`, `verse-per-line`, `reader-size`, `listen-rate`, `listen-pace`, `listen-continue`, `contents-mode`, `timeline-mode`, and `mark-canon`

The server item-key validator also restricts accepted names to those families. Item values are limited to 32 KB; requests are batched. Saved and diary deletions use tombstones. The client explicitly does not sync recent searches, audio position, voice choice, or panel state. Private question Threads are excluded.

**Important:** The account UI's general explanatory copy says "a few settings" and the privacy/account documentation is more detailed. Any future allowlist change must update the UI copy, privacy text, server validator, tests, and data-retention description together.

## 4. Backup and restore observed

The reader's `thebook.saved` JSON backup is version 3 and includes:

- `items`: saved verses and notes
- `diary`: diary entries
- `questionThreads`: private saved Threads and their notes

Restore merges entries by stable IDs rather than replacing existing collections. Older backup versions without diary or Thread fields remain supported. The diary also offers a separate plain-text export. Account-server export is a separate operation and must not be confused with the browser backup.

## 5. Risk register — evidence and next checks

These are engineering risks requiring tests or code inspection; they are not all confirmed defects.

### P0 — persistence truth and privacy boundaries

1. **IndexedDB startup race / stale mirror.** Startup restores records marked as IndexedDB overrides. The general storage code needs adversarial tests where a newer localStorage write or account-sync write occurs while the IndexedDB startup transaction is still completing. The Thread exception already documents one stale-cache hazard; equivalent lifecycle coverage is needed for the other durable keys.
2. **Diary dual-write result handling.** `writeDiary` writes `diary-copy` first and then checks the main `diary` write. The secondary write's return value is not checked. Confirm the intended promise when one copy succeeds and the other fails, including IndexedDB fallback and full-storage cases.
3. **Account sync vs local persistence.** The account adapter writes remote values directly to localStorage, not through the reader's storage wrapper. Verify that remote updates correctly refresh or invalidate IndexedDB cache entries and that a stale mirror cannot later replace the received value.
2. **IndexedDB-only records are invisible to the sync adapter. Confirmed from the current code paths.** The reader's `store.get` can return a durable `saved` or `diary` value from IndexedDB when localStorage writes have failed. The account adapter's `get` helper reads localStorage directly, and `currentItems()` builds the sync payload from that helper. Therefore records held only in IndexedDB are available to the reader but are omitted from the account sync scan. This does not erase the local IndexedDB copy, but it violates the expectation that a signed-in reader's saved items and diary are kept in step across devices. Fix only after designing one shared, synchronous snapshot contract for the sync adapter; do not work around it by weakening the privacy boundary or pretending the localStorage copy exists.

4. **No accidental sync expansion.** Add a single explicit test asserting that `question-threads`, `diary-draft*`, `recent-searches`, `listen-at`, `listen-voice`, UI state, and corrupt quarantine records never reach the account API.
5. **Private Thread backup honesty.** Threads are localStorage-only, but included in manual version 3 backup. Test that backup/restore handles quota failure and malformed Thread payloads without claiming a successful restore or overwriting existing private data.

### P1 — data integrity and migration

6. **Corrupt-data recovery.** Test malformed JSON for every durable key and verify quarantine preserves the exact raw value before a replacement is accepted.
7. **Diary shadow reconciliation.** Test main missing, main corrupt, shadow missing, shadow corrupt, both divergent, and failed writes. The recovery rule should be deterministic and documented.
8. **Legacy bookmarks migration.** Preserve the old key if the new `saved` write fails; test the migration's behavior when the old and new formats coexist.
9. **Schema migration.** Current schema version is 2. Test upgrades from absent/older versions, future versions, and partially migrated records without destructive downgrade.
10. **Cross-tab behavior.** A storage event handler redraws Saved/Diary views. Add explicit multi-tab tests for simultaneous edits, deletion, and stale UI.
11. **Caps and oversized records.** Verify that collection caps and per-item size limits are visible to the reader and that a backup reports exactly what it contains.

### P2 — maintainability and user control

12. **Central registry.** Replace scattered key names and overlapping allowlists with a documented registry or equivalent contract, but only after behavior tests exist.
13. **Backup coverage.** Explicitly distinguish browser backup, account-server export, and local-only preferences so users are not led to believe one export contains everything.
14. **Lifecycle cleanup.** Define which obsolete migration markers and stale keys can ever be removed, and only remove them with tested migrations.

## 6. Required test matrix before changing persistence code

| Scenario | Data classes | Expected result |
| --- | --- | --- |
| Normal write, reload, second tab | saved, diary, Threads, drafts | Correct value remains; no stale overwrite |
| localStorage quota, IndexedDB available | saved, diary, drafts | Durable fallback is explicit; data returns after reload |
| localStorage and IndexedDB unavailable | all personal writing | UI reports not saved; typed text remains in the form |
| IndexedDB startup delayed | every durable key | Newer write wins over stale startup data |
| Account remote update during startup | saved, diary, last, settings | Remote value wins only by defined timestamp rule; stale cache cannot revert it |
| Delete and reload | saved, diary, Threads | Deleted record stays deleted; no cache resurrection |
| Corrupt primary / intact backup | saved, diary, Threads | Raw corrupt bytes preserved; valid backup restored deterministically |
| Backup then clean-browser restore | saved, diary, Threads | All included data restored exactly once |
| Signed-in sync audit | allowlisted and excluded keys | Only explicit allowlist is transmitted |
| Sign-out / account deletion | account and sync metadata | Server session/data behavior matches UI; local reader data remains |

## 7. Exit criteria for this inventory

- Every key/family has an owner, privacy class, durability promise, backup behavior, and sync eligibility.
- Every account-sync key is explicitly allowlisted at client and server.
- Private Thread data remains local-only and is not silently copied into IndexedDB or account sync.
- The high-risk lifecycle scenarios above are covered by tests before storage implementation changes.
- No production deployment or hosting changes are part of this work.
