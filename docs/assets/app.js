/* ------------------------------------------------------------------ *
   The Book — chronological reader
   Plain ES modules-free JavaScript, no build step, no dependencies.
 * ------------------------------------------------------------------ */
(function () {
  "use strict";

  var DATA = "data/";
  var main = document.getElementById("main");

  /* The static HTML points crawlers and no-script visitors at real pages.
     With the reader running, the same navigation stays inside the reader. */
  document.querySelectorAll("a[data-reader-route]").forEach(function (a) {
    a.addEventListener("click", function (event) {
      if (event.defaultPrevented || event.button !== 0 ||
          event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      location.hash = "#/" + a.getAttribute("data-reader-route");
    });
  });

  /* ---------------- tiny helpers ---------------- */

  function el(tag, attrs, kids) {
    var n = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      var v = attrs[k];
      if (v === null || v === undefined || v === false) return;
      if (k === "class") n.className = v;
      else if (k === "html") n.innerHTML = v;
      else if (k === "text") n.textContent = v;
      else if (k.slice(0, 2) === "on") n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v === true ? "" : v);
    });
    (kids || []).forEach(function (c) {
      if (c === null || c === undefined) return;
      n.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
    });
    return n;
  }


  /* Scripture words of a verse, including a Charles Greek parallel but not
     the G^g siglum or any chapter subtitle. Search and citations use this. */
  function versePlain(v) {
    var t = v.t || "";
    (v.alts || []).forEach(function (a) { t += " " + (a.t || ""); });
    return t;
  }

  function scroller(inner, label) {
    return el("div", {
      class: "scroller", tabindex: "0", role: "region",
      "aria-label": label || "Table, scrollable sideways"
    }, [inner]);
  }

  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function titleCase(s) {
    var small = /^(of|the|and|to|in|a|on|for|with|from|by|as|at|its)$/;
    return s.toLowerCase().replace(/[^\s\-/(]+/g, function (w, i) {
      if (i > 0 && small.test(w)) return w;
      return w.charAt(0).toUpperCase() + w.slice(1);
    }).replace(/\b(i|ii|iii|iv|v|vi|vii|viii|ix|x|xi|xii|bce|ce|nt|ot|web)\b/gi,
      function (m) { return m.toUpperCase(); });
  }

  var BASE_TITLE = document.title;

  function setTitle(what) {
    document.title = what ? what + " — The Book" : BASE_TITLE;
  }

  /* The lowercase word sequence of a string, punctuation dropped, so that
     "SIMILITUDE 1" and "Similitude 1" are the same thing said twice. */
  function bareWords(s) {
    return String(s).toLowerCase().split(/[^a-z0-9]+/)
      .filter(function (w) { return !!w; });
  }

  function chapterHeading(workTitle, label) {
    var rest = String(label).replace(/^Chapter\s+/i, "").trim();

    /* The label is the whole title and nothing else -- Hermas's
       "Similitude 1" inside the work "SIMILITUDE 1". There is no number to
       keep hold of, so the repeat is the entire label and the title alone is
       the answer. Only safe because such a work is a single chapter, which
       build_pages.py asserts. */
    if (bareWords(rest).join(" ") === bareWords(workTitle).join(" ")) {
      return titleCase(workTitle);
    }

    var inTitle = {};
    bareWords(workTitle).forEach(function (w) { inTitle[w] = true; });

    var words = rest.split(/\s+/);
    var run = 0, named = false;
    /* Never as far as the last word. "1 ENOCH 83" belongs to "1 ENOCH: DREAM
       VISIONS ... (chapters 83-108)", which contains 83 as well as 1 and
       ENOCH: consuming the lot would leave every chapter of that volume with
       the same title, which is the bug this whole helper exists to fix. */
    for (var i = 0; i < words.length - 1; i++) {
      var bare = words[i].toLowerCase().replace(/[^a-z0-9]/g, "");
      if (!bare || !inTitle[bare]) break;
      run = i + 1;
      if (bare.length >= 4) named = true;
    }
    if (named) {
      rest = words.slice(run).join(" ").replace(/^[^A-Za-z0-9]+/, "").trim();
    }
    return (titleCase(workTitle) + (rest ? " " + rest : "")).trim();
  }

  /* Screen readers get told about things that happen without a page change:
     saving, copying, search finishing. Without this the app is silent to
     anyone not watching the pixels. */
  /* In the document from the first line rather than created on the first
     announcement. A live region that appears and is filled in the same breath
     is a region several screen readers do not announce at all -- they watch
     for changes inside a region they already know about -- so the first thing
     the site ever had to say was the thing most likely to be missed. */
  var liveRegion = el("div", {
    class: "sr-only", role: "status",
    "aria-live": "polite", "aria-atomic": "true"
  });
  document.body.appendChild(liveRegion);

  function announce(message) {
    liveRegion.textContent = "";
    setTimeout(function () { liveRegion.textContent = message; }, 60);
  }

  /* The same message, seen. A screen reader hears announce(); everybody else
     used to see nothing at all after keeping an entry, because the page
     redraws around it. A short line at the foot of the screen, gone on its
     own, says it was kept. */
  var toastTimer = null;
  function toast(message, warn) {
    var t = document.getElementById("toast");
    if (!t) {
      t = el("div", { id: "toast", class: "toast", "aria-hidden": "true" });
      document.body.appendChild(t);
    }
    t.textContent = message;
    t.className = "toast is-on" + (warn ? " is-warn" : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.className = "toast"; }, warn ? 6000 : 2200);
  }

  var cache = {};
  function getJSON(path) {
    // The single-file build inlines every data file under this global, so
    // the same code runs served-over-HTTP and opened straight from disk.
    if (window.__BOOK__ && window.__BOOK__[path]) {
      return Promise.resolve(window.__BOOK__[path]);
    }
    if (cache[path]) return cache[path];
    cache[path] = fetch(DATA + path).then(function (r) {
      if (!r.ok) throw new Error(path + " -> " + r.status);
      return r.json();
    });
    return cache[path];
  }

  function fmt(n) { return n.toLocaleString("en-US"); }

  /* ---------------- persistent settings ---------------- */

  var storageWorks = true;

  var PFX = "thebook:";
  var memory = {};
  var DURABLE = /^(saved|diary|diary-copy|diary-draft.*|schema)$/;

  // The only reader records an account may copy to another device. Keep this
  // allowlist beside the storage owner, not in a second localStorage reader.
  var SYNC_SETTINGS = ["theme", "verse-per-line", "reader-size", "listen-rate",
    "listen-pace", "listen-continue", "contents-mode", "timeline-mode", "mark-canon"];
  function notifySyncStorageWrite(key) {
    if (key !== "saved" && key !== "diary" && key !== "last" &&
        SYNC_SETTINGS.indexOf(key) === -1) return;
    try {
      window.dispatchEvent(new CustomEvent("thebook:storage-write", {
        detail: { key: key }
      }));
    } catch (e) { /* the next explicit sync still takes a complete snapshot */ }
  }
  var idb = { db: null, ok: false, loaded: false, hydrated: false, failed: false, cache: {}, waiters: [], syncWaiters: [], mutations: {}, dropped: {} };

  function lsGet(k) {
    try { return localStorage.getItem(PFX + k); } catch (e) { return null; }
  }
  function quarantine(k, raw) {
    if (/^corrupt:/.test(k)) return;
    try {
      if (localStorage.getItem(PFX + "corrupt:" + k) !== raw) {
        localStorage.setItem(PFX + "corrupt:" + k, raw);
      }
    } catch (e) { /* the IndexedDB copy below is the other chance */ }
    idbPut("corrupt:" + k, raw, false);
  }
  function idbPut(k, v, override) {
    idb.mutations[k] = (idb.mutations[k] || 0) + 1;
    delete idb.dropped[k];
    idb.cache[k] = { v: v, o: !!override, t: Date.now() };
    if (!idb.db) return;
    try {
      var tx = idb.db.transaction("kv", "readwrite");
      tx.objectStore("kv").put({ v: v, o: !!override, t: Date.now() }, k);
      tx.onerror = function () {
        idb.ok = false;
        if (override) { try { memory[k] = JSON.stringify(v); } catch (e) {} storageWorks = false; }
        storageTrouble();
      };
    } catch (e) { idb.ok = false; }
  }
  function idbDrop(k) {
    idb.mutations[k] = (idb.mutations[k] || 0) + 1;
    idb.dropped[k] = true;
    delete idb.cache[k];
    if (!idb.db) return;
    try { idb.db.transaction("kv", "readwrite").objectStore("kv").delete(k); }
    catch (e) { /* the tombstone still prevents stale startup hydration */ }
  }
  /* Opened once. Everything it holds is read into idb.cache, so get() stays
     synchronous; values localStorage had refused are written back into it if
     it will take them now. Resolves either way, within a second and a half,
     so a browser with no IndexedDB never holds the page up. */
  var idbReady = new Promise(function (resolve) {
    var done = false;
    var flushStartupMutationsToIDB = function (cacheAtHydration) {
      return new Promise(function (resolve) {
        if (!idb.ok || !idb.db) { resolve(false); return; }
        var queuedMemory = {}, cacheKeys = Object.keys(cacheAtHydration || {});
        var memoryKeys = Object.keys(memory), droppedKeys = Object.keys(idb.dropped);
        if (!cacheKeys.length && !memoryKeys.length && !droppedKeys.length) {
          resolve(true); return;
        }
        try {
          var tx = idb.db.transaction("kv", "readwrite");
          var os = tx.objectStore("kv");
          cacheKeys.forEach(function (k) {
            var rec = idb.cache[k];
            if (rec && !idb.dropped[k]) os.put(rec, k);
          });
          memoryKeys.forEach(function (k) {
            var raw = memory[k], rec = { v: JSON.parse(raw), o: true, t: Date.now() };
            queuedMemory[k] = { raw: raw, rec: rec, mutation: idb.mutations[k] || 0 };
            os.put(rec, k);
          });
          droppedKeys.forEach(function (k) { os.delete(k); });
          tx.oncomplete = function () {
            Object.keys(queuedMemory).forEach(function (k) {
              var item = queuedMemory[k];
              if ((idb.mutations[k] || 0) !== item.mutation || memory[k] !== item.raw) return;
              idb.cache[k] = item.rec;
              delete memory[k];
            });
            storageWorks = true;
            resolve(true);
          };
          tx.onerror = tx.onabort = function () {
            idb.ok = false; storageWorks = false; resolve(false);
          };
        } catch (e) {
          idb.ok = false; storageWorks = false; resolve(false);
        }
      });
    };
    var notifyStorageWaiters = function () {
      idb.waiters.forEach(function (f) { try { f(); } catch (e) {} });
    };
    var finish = function () {
      if (done) return;
      done = true; idb.loaded = true;
      notifyStorageWaiters();
      resolve();
    };
    /* The UI may stop waiting after 1.5s, but account sync has its own
       stricter gate and must wait for actual hydration or a definitive error. */
    setTimeout(finish, 1500);
    var finishSync = function (ok) {
      idb.hydrated = !!ok;
      idb.failed = !ok;
      var waiters = idb.syncWaiters.slice();
      idb.syncWaiters.length = 0;
      waiters.forEach(function (f) { try { f(idb.hydrated); } catch (e) {} });
    };
    try {
      if (!window.indexedDB) {
        finishSync(true); finish(); return;
      }
      var req = indexedDB.open("thebook", 1);
      req.onupgradeneeded = function () { req.result.createObjectStore("kv"); };
      req.onerror = function () { finishSync(false); finish(); };
      /* A blocked open is not a failed open. Another tab may release the
         connection later. Keep account sync paused until the request either
         succeeds and hydration completes, or reports a real error. */
      req.onblocked = function () {};
      req.onsuccess = function () {
        var db = req.result;
        idb.db = db;
        try {
          var cacheAtHydration = Object.assign({}, idb.cache);
          var tx = db.transaction("kv", "readwrite");
          var os = tx.objectStore("kv");
          os.put(Date.now(), "__probe");
          var keys = os.getAllKeys(), vals = os.getAll();
          tx.oncomplete = function () {
            idb.ok = true;
            keys.result.forEach(function (k, i) {
              var rec = vals.result[i];
              if (k === "__probe" || !rec || typeof rec !== "object") return;
              if (idb.dropped[k]) return;
              if (Object.prototype.hasOwnProperty.call(cacheAtHydration, k) ||
                  Object.prototype.hasOwnProperty.call(idb.cache, k)) return;
              idb.cache[k] = rec;
            });
            /* Persist the pre-open cache, queued writes and deletion
               tombstones together, and wait for the transaction to commit. */
            flushStartupMutationsToIDB(cacheAtHydration).then(function (memoryFlushed) {
              if (!memoryFlushed) {
                finishSync(false); finish(); return;
              }
              var storageWarning = document.getElementById("storage-warn");
              if (storageWarning) storageWarning.remove();
              Object.keys(idb.cache).forEach(function (k) {
                var rec = idb.cache[k];
                if (k === "question-threads") { idbDrop(k); return; }
                if (rec.o || (DURABLE.test(k) && lsGet(k) === null)) idb.changed = true;
                if (!rec.o) return;
                try {
                  localStorage.setItem(PFX + k, JSON.stringify(rec.v));
                  rec.o = false; idbPut(k, rec.v, false);
                } catch (e) { /* still full; IndexedDB keeps holding it */ }
              });
              finishSync(true);
              var alreadyFinished = done;
              finish();
              if (alreadyFinished) notifyStorageWaiters();
            });
          };
          tx.onerror = tx.onabort = function () {
            finishSync(false); finish();
          };
        } catch (e) {
          finishSync(false); finish();
        }
      };
    } catch (e) {
      finishSync(false); finish();
    }
  });

  /* A strip at the top of every page, once, when nothing can be kept at all.
     The diary and saved pages say it again where it matters; this is for the
     reader who is about to type something somewhere else. */
  function storageTrouble() {
    if (!idb.loaded) { store.ready(storageTrouble); return; }
    if (idb.ok || document.getElementById("storage-warn")) return;
    if (!Object.keys(memory).length) return;
    var bar = el("div", { id: "storage-warn", class: "storage-banner", role: "alert" }, [
      "This browser is not letting the site keep anything right now. What you " +
      "write stays only while this tab is open. Use “Keep a copy” on the Diary " +
      "or Saved page to download it before you close the tab."
    ]);
    var main = document.getElementById("main") || document.body;
    main.parentNode.insertBefore(bar, main);
  }

  var store = {
    get: function (k, d) {
      /* Private question Threads have one source of truth: localStorage.
         Never consult the asynchronous IndexedDB cache for this key. Even a
         cache entry marked non-override can be stale when the page first
         renders, before IndexedDB's startup transaction has completed. */
      if (k === "question-threads") {
        var threadRaw = lsGet(k);
        if (threadRaw === null) return d;
        try { return JSON.parse(threadRaw); }
        catch (e) { quarantine(k, threadRaw); return d; }
      }
      if (Object.prototype.hasOwnProperty.call(memory, k)) {
        try { return JSON.parse(memory[k]); } catch (e) { return d; }
      }
      var rec = idb.cache[k];
      var copy = function () {
        try { return JSON.parse(JSON.stringify(rec.v)); } catch (e) { return d; }
      };
      if (rec && rec.o) return copy();
      var raw = lsGet(k);
      if (raw === null) return rec ? copy() : d;
      try { return JSON.parse(raw); }
      catch (e) { quarantine(k, raw); return rec ? copy() : d; }
    },
    /* True only when the value is somewhere that outlives the tab. */
    set: function (k, v) {
      var json;
      try { json = JSON.stringify(v); } catch (e) { return false; }
      /* This is intentionally local-only. A failed local write must be
         reported rather than silently moving private reflections into a
         second store with different startup and deletion semantics. */
      if (k === "question-threads") {
        try {
          localStorage.setItem(PFX + k, json);
          delete memory[k];
          idbDrop(k);
          return true;
        } catch (e) { return false; }
      }
      try {
        localStorage.setItem(PFX + k, json);
        delete memory[k];
        storageWorks = true;
        if (DURABLE.test(k)) idbPut(k, v, false);
        else if (idb.cache[k]) idbDrop(k);
        notifySyncStorageWrite(k);
        return true;
      } catch (e) {
        if (idb.ok) {
          delete memory[k];
          idbPut(k, v, true);
          storageWorks = true;
          notifySyncStorageWrite(k);
          return true;
        }
        memory[k] = json;
        storageWorks = false;
        storageTrouble();
        return false;
      }
    },
    remove: function (k) {
      delete memory[k];
      try { localStorage.removeItem(PFX + k); } catch (e) {}
      if (DURABLE.test(k) || idb.cache[k] || k === "question-threads") idbDrop(k);
      notifySyncStorageWrite(k);
    },
    /* A deliberately narrow contract: account sync can see only the explicit
       sync allowlist, and all reads go through this storage wrapper so an
       IndexedDB-only durable record is not invisible to another device. */
    syncSnapshot: function () {
      function readSyncValue(key, fallback, valid) {
        var value = store.get(key, fallback);
        var raw = lsGet(key);
        var hasMemory = Object.prototype.hasOwnProperty.call(memory, key);
        var rec = idb.cache[key];
        if (hasMemory) return { value: value, valid: valid(value) };
        if (rec && rec.o) {
          if (rec.d) return { value: fallback, valid: true };
          return valid(rec.v) ? { value: rec.v, valid: true } : { value: fallback, valid: false };
        }
        if (raw !== null) {
          try {
            var parsed = JSON.parse(raw);
            if (valid(parsed)) return { value: parsed, valid: true };
          } catch (e) { /* use a valid IndexedDB mirror below, if present */ }
          if (rec && rec.d) return { value: fallback, valid: true };
          if (rec && valid(rec.v)) return { value: rec.v, valid: true };
          return { value: fallback, valid: false };
        }
        if (rec) {
          if (rec.d) return { value: fallback, valid: true };
          return valid(rec.v) ? { value: rec.v, valid: true } : { value: fallback, valid: false };
        }
        return valid(value) ? { value: value, valid: true } : { value: fallback, valid: false };
      }
      var settings = {};
      SYNC_SETTINGS.forEach(function (name) {
        var value = store.get(name, undefined);
        if (value !== undefined) settings[name] = value;
      });
      var savedRead = readSyncValue("saved", [], Array.isArray);
      var diaryRead = readSyncValue("diary", null, function (value) {
        return value === null || Array.isArray(value);
      });
      if (!Array.isArray(diaryRead.value)) {
        var copyRead = readSyncValue("diary-copy", [], Array.isArray);
        if (copyRead.valid) diaryRead = copyRead;
        else diaryRead = { value: [], valid: false };
      }
      var lastRead = readSyncValue("last", null, function (value) {
        return value === null || (!!value && typeof value === "object" && !Array.isArray(value));
      });
      return {
        saved: Array.isArray(savedRead.value) ? savedRead.value : [],
        diary: Array.isArray(diaryRead.value) ? diaryRead.value : [],
        last: lastRead.value,
        settings: settings,
        validity: { saved: savedRead.valid, diary: diaryRead.valid, last: lastRead.valid }
      };
    },
    /* Remote sync writes return through the same owner as local reader writes.
       Unknown keys (including private Threads) are rejected, not persisted. */
    syncWrite: function (values) {
      if (!values || typeof values !== "object" || Array.isArray(values)) return false;
      var allowed = { saved: 1, diary: 1, "diary-copy": 1, last: 1 };
      SYNC_SETTINGS.forEach(function (name) { allowed[name] = 1; });
      var ok = true;
      Object.keys(values).forEach(function (key) {
        if (!allowed[key] || !store.set(key, values[key])) ok = false;
      });
      return ok;
    },
    syncReady: function (f) { if (idb.hydrated || idb.failed) f(idb.hydrated); else idb.syncWaiters.push(f); },
    /* False once a write has been refused. Read it after set(), not before:
       a quota is only ever discovered by trying. */
    works: function () { return storageWorks; },
    /* Runs f once IndexedDB has been read (at once if it already has). */
    ready: function (f) { if (idb.loaded) f(); else idb.waiters.push(f); }
  };
  window.TheBookStorage = {
    syncSnapshot: function () { return store.syncSnapshot(); },
    syncWrite: function (values) { return store.syncWrite(values); },
    ready: function (f) { return store.syncReady(f); }
  };

  /* The schema the stored data is in. Version 2 is the diary with its second
     copy. Migrations only ever add: nothing older is deleted, and a version
     this build does not know is left exactly as it is. */
  var SCHEMA = 2;
  (function migrate() {
    var have = store.get("schema", 1);
    if (typeof have !== "number" || have >= SCHEMA) return;
    if (lsGet("diary") === null && lsGet("saved") === null) return;  // nothing to migrate yet
    var diary = store.get("diary", null);
    if (Array.isArray(diary) && !Array.isArray(store.get("diary-copy", null))) {
      store.set("diary-copy", diary);
    }
    store.set("schema", SCHEMA);
  })();

  /* Everything typed and not yet written is flushed here: when the tab is
     hidden, closed, or the page is about to change. A phone that discards a
     background tab gives no other warning. */
  var flushers = [];
  function flushAll() {
    flushers = flushers.filter(function (f) { return f() !== false; });
  }
  window.addEventListener("pagehide", flushAll);
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "hidden") flushAll();
  });
  window.addEventListener("beforeunload", flushAll);

  /* Why the write failed, in the terms that decide what the reader can do
     about it. Quota is recoverable by removing saved items; private browsing
     is not recoverable at all, and saying "try again" there would be a lie. */
  var STORAGE_FAILED = "This browser is not letting the page store anything, " +
    "so that was not kept. Private browsing usually does this, and so does a " +
    "browser that has run out of room for this site.";

  /* ---------------- theme ---------------- */

  var themeBtn = document.getElementById("theme");
  function applyTheme(t) {
    document.documentElement.setAttribute("data-theme", t);
    themeBtn.textContent = t === "dark" ? "☾" : t === "light" ? "☀" : "◐";
    themeBtn.title = "Theme: " + t + " (click to change)";
  }
  applyTheme(store.get("theme", "auto"));
  themeBtn.addEventListener("click", function () {
    var order = ["auto", "light", "dark"];
    var next = order[(order.indexOf(store.get("theme", "auto")) + 1) % 3];
    store.set("theme", next);
    applyTheme(next);
  });

  /* Anonymous click counts for links marked data-track (see
     docs/assets/track.js): {event, source page} to this site's own
     /api/event, which only adds one to a daily total. No cookie, no
     storage, no identifier. */
  document.addEventListener("click", function (ev) {
    var a = ev.target && ev.target.closest ? ev.target.closest("a[data-track]") : null;
    if (!a || !navigator.sendBeacon || location.protocol === "file:") return;
    try {
      navigator.sendBeacon("/api/event", JSON.stringify({
        e: a.getAttribute("data-track"), s: a.getAttribute("data-src") || "" }));
    } catch (_) { /* counting must never get in the way of the link */ }
  }, true);

  /* ---------------- resume reading ---------------- */

  var resumeBtn = document.getElementById("resume");
  function refreshResume() {
    var last = store.get("last", null);
    if (last && last.work) {
      resumeBtn.hidden = false;
      resumeBtn.textContent = "Resume " + titleCase(last.title || last.work);
      resumeBtn.onclick = function () {
        location.hash = "#/read/" + last.work + "/" + last.chapter;
      };
    } else {
      resumeBtn.hidden = true;
    }
  }

  /* ================================================================
     HOME — the chronological timeline
     ================================================================ */


  var SEARCH_MEMORY = 5;

  function rememberSearch(query) {
    var term = String(query || "").trim();
    if (term.length < 3) return;
    var recent = store.get("recent-searches", []);
    if (!Array.isArray(recent)) recent = [];
    recent = recent.filter(function (x) { return x !== term; });
    recent.unshift(term);
    store.set("recent-searches", recent.slice(0, SEARCH_MEMORY));
  }

  /* One passage a day, and the same one all day.

     Seeded on the date and the term, so the card does not reshuffle every
     time the page is opened -- a passage that changes on every reload is a
     slot machine rather than a reading. */
  function daySeed(extra) {
    var key = new Date().toISOString().slice(0, 10) + "|" + (extra || "");
    var h = 2166136261;
    for (var i = 0; i < key.length; i++) {
      h ^= key.charCodeAt(i);
      h = (h * 16777619) >>> 0;
    }
    return h;
  }

  function todaysPassage(manifest, done) {
    var recent = store.get("recent-searches", []);
    if (!Array.isArray(recent) || !recent.length) { done(null); return; }

    // The most recent search that the index actually knows a word of.
    var term = recent[0];
    var terms = tokenise(term);
    if (!terms.length) { done(null); return; }
    var word = terms[daySeed(term) % terms.length];
    var shard = /^[a-z]/.test(word) ? word[0] : "0";

    Promise.all([getJSON("chapters.json"),
                 getJSON("index/" + shard + ".json").catch(function () { return {}; })])
      .then(function (loaded) {
        var table = loaded[0], index = loaded[1];
        var ids = [];
        Object.keys(index).forEach(function (token) {
          if (token.indexOf(word) === 0) {
            ids = ids.concat(index[token] || []);
          }
        });
        if (!ids.length) { done(null); return; }

        var cid = ids[daySeed(term + word) % ids.length];
        var row = table.chapters[cid];
        if (!row) { done(null); return; }

        return getJSON("works/" + row[0] + ".json").then(function (work) {
          var chapter = work.chapters[row[1]];
          if (!chapter) { done(null); return; }
          var units = (chapter.verses || []).filter(function (v) {
            return new RegExp("\\b" + word, "i").test(fold(versePlain(v)));
          });
          if (!units.length) { done(null); return; }
          var verse = units[daySeed(term + cid) % units.length];
          done({
            work: row[0], workTitle: row[3], chapterIdx: row[1],
            label: row[2], verse: verse.v, text: versePlain(verse), term: term
          });
        });
      }).catch(function () { done(null); });
  }

  function passageCard(manifest, found) {
    var box = el("section", { class: "today" });
    box.appendChild(el("p", { class: "today-eyebrow", text:
      "Today, because you searched \u201c" + found.term + "\u201d" }));
    box.appendChild(el("blockquote", { class: "today-text", text: found.text }));

    var foot = el("p", { class: "today-foot" });
    foot.appendChild(el("a", {
      class: "today-ref",
      href: "#/read/" + found.work + "/" + found.chapterIdx +
            (found.verse ? "/v" + found.verse : ""),
      text: titleCase(found.workTitle) + " \u00b7 " + found.label +
            (found.verse ? ":" + found.verse : "")
    }));
    foot.appendChild(el("button", {
      class: "today-forget", text: "Forget my searches",
      title: "Clears the searches this card is chosen from",
      onclick: function () {
        store.set("recent-searches", []);
        var note = el("p", { class: "today-eyebrow", text:
          "Forgotten. The card comes back the next time you search." });
        box.innerHTML = "";
        box.appendChild(note);
        announce("Recent searches cleared.");
      }
    }));
    box.appendChild(foot);
    return box;
  }

  function readingOrder() {
    return store.get("reading-order", "written") === "story" ? "story" : "written";
  }

  /* The story order is every chapter once. getJSON caches the file; the
     index is built once on that same object. */
  function loadStoryOrder() {
    return getJSON("story-order.json").then(function (order) {
      if (order.byWork) return order;
      var byWork = {};
      order.runs.forEach(function (run, n) {
        run._n = n;
        if (!byWork[run.work]) byWork[run.work] = [];
        byWork[run.work].push(run);
      });
      order.byWork = byWork;
      return order;
    });
  }

  function storyPlace(order, workId, idx) {
    var runs = order.byWork[workId] || [];
    for (var i = 0; i < runs.length; i++) {
      var run = runs[i];
      if (idx < run.from || idx > run.to) continue;
      var prev = idx > run.from
        ? { work: workId, idx: idx - 1 }
        : (run._n > 0
            ? { work: order.runs[run._n - 1].work, idx: order.runs[run._n - 1].to }
            : null);
      var next = idx < run.to
        ? { work: workId, idx: idx + 1 }
        : (run._n + 1 < order.runs.length
            ? { work: order.runs[run._n + 1].work, idx: order.runs[run._n + 1].from }
            : null);
      return {
        at: run.at + (idx - run.from),
        count: order.count,
        prev: prev,
        next: next,
        era: run.era
      };
    }
    return null;
  }

  function workById(manifest, workId) {
    var found = null;
    manifest.sections.forEach(function (s) {
      s.works.forEach(function (w) { if (w.id === workId) found = w; });
    });
    return found;
  }

  function orderToggle() {
    var seg = el("div", { class: "seg", role: "group", "aria-label": "Reading order" });
    [["written", "Written order"], ["story", "As a story"]].forEach(function (p) {
      seg.appendChild(el("button", {
        type: "button",
        "aria-pressed": readingOrder() === p[0] ? "true" : "false",
        text: p[1],
        onclick: function () {
          if (readingOrder() === p[0]) return;
          store.set("reading-order", p[0]);
          route();
        }
      }));
    });
    return seg;
  }

  function runLabel(run) {
    var n = run.to - run.from + 1;
    if (n === 1) return run.n1 != null ? "Chapter " + run.n1 : "1 chapter";
    if (run.n1 != null && run.n2 != null) return "Chapters " + run.n1 + "\u2013" + run.n2;
    return n + " chapters";
  }

  function paintStoryLine(line, manifest, order) {
    line.innerHTML = "";
    var runsByEra = {};
    order.runs.forEach(function (run) {
      if (!runsByEra[run.era]) runsByEra[run.era] = [];
      runsByEra[run.era].push(run);
    });
    order.eras.forEach(function (era, eraIndex) {
      var runs = runsByEra[era.id];
      if (!runs || !runs.length) return;
      var chapters = 0;
      runs.forEach(function (run) { chapters += run.to - run.from + 1; });
      var defaultOpen = eraIndex === 0;
      var openState = store.get("story-era:" + era.id, defaultOpen);
      var grid = el("div", { class: "works" });
      runs.forEach(function (run) {
        var meta = workById(manifest, run.work);
        var bits = [runLabel(run)];
        if (run.note) bits.push(run.note);
        grid.appendChild(el("a", {
          class: "work",
          href: "#/read/" + run.work + "/" + run.from,
          "data-work": run.work
        }, [
          el("span", { class: "work-title", text: titleCase(meta ? meta.title : run.work) }),
          el("span", { class: "work-meta", text: bits.join(" ") })
        ]));
      });
      var body = el("div", { class: "era-body" }, [grid]);
      var box = el("div", {
        class: "era" + (openState ? " open" : ""),
        "data-era": "story:" + era.id,
        "data-era-key": "story-era:" + era.id,
        "data-open-default": defaultOpen ? "1" : "0"
      });
      var head = el("button", {
        class: "era-head",
        "aria-expanded": openState ? "true" : "false",
        onclick: function () {
          var now = !box.classList.contains("open");
          box.classList.toggle("open", now);
          head.setAttribute("aria-expanded", now ? "true" : "false");
          store.set("story-era:" + era.id, now);
        }
      }, [
        el("span", { class: "era-num", text: String(eraIndex + 1) }),
        el("span", { class: "era-name", text: era.label }),
        el("span", { class: "era-count", text: chapters + (chapters === 1 ? " chapter" : " chapters") })
      ]);
      box.appendChild(head);
      box.appendChild(body);
      line.appendChild(box);
    });
  }

  /* The four ways to read, offered at the top of the front page. Two of them
     are the shelf's own reading orders (written, story); Canonical opens the
     Contents with its Canonical switch chosen; Stories is the plain page of
     named episodes in the order they happened. */
  function showShelf() {
    var tries = 0;
    (function tick() {
      var line = document.querySelector("main .timeline");
      if (line && !line.querySelector(".loading")) {
        var target = document.querySelector("main .toolbar") || line;
        target.scrollIntoView({ block: "start", behavior: "auto" });
        return;
      }
      if (++tries < 60) setTimeout(tick, 50);
    })();
  }

  function chooseHomeOrder(order) {
    store.set("reading-order", order);
    /* ?order= is re-applied on every route, so it has to agree with the choice. */
    try {
      var url = new URL(location.href);
      url.searchParams.set("order", order);
      history.replaceState(null, "", url.pathname + url.search + "#/");
    } catch (e) {
      if (location.hash !== "#/" && location.hash !== "" && location.hash !== "#") location.hash = "#/";
    }
    route();
    showShelf();
  }

  function heroPerspectives(asStory) {
    var here = function (on) { return on ? "true" : null; };
    var card = function (tag, attrs, name, says) {
      attrs.class = "hero-perspective";
      return el(tag, attrs, [
        el("strong", { class: "hero-perspective-name", text: name }),
        el("span", { class: "hero-perspective-says", text: says })
      ]);
    };
    return el("nav", { class: "hero-perspectives", "aria-label": "Four ways to read" }, [
      card("button", { type: "button", "aria-current": here(!asStory),
        onclick: function () { chooseHomeOrder("written"); } },
        "As it was written", "By when each book was written"),
      card("button", { type: "button", "aria-current": here(asStory),
        onclick: function () { chooseHomeOrder("story"); } },
        "As a story", "Chapters in the order events are told"),
      card("a", { href: "#/contents", onclick: function () { store.set("contents-mode", "canon"); } },
        "Canonical", "The order a printed Bible uses"),
      card("a", { href: "/stories/", "data-track": "home_chip", "data-src": "stories" },
        "Stories", "Named episodes, in story order")
    ]);
  }

  function viewHome(manifest) {
    var t = manifest.totals;
    var wrap = el("div", { class: "wrap" });
    var asStory = readingOrder() === "story";

    var opening = null;
    manifest.sections.some(function (s) {
      if (!s.roman) return false;
      return s.works.some(function (w) {
        if (w.chapters > 0) { opening = { work: w, section: s }; return true; }
        return false;
      });
    });

    var lastRead = store.get("last", null);
    var primaryHref = (lastRead && lastRead.work)
      ? "#/read/" + lastRead.work + "/" + (lastRead.chapter || 0)
      : (asStory
          ? "#/read/genesis/0"
          : (opening ? "#/read/" + opening.work.id + "/0" : "#/read/the-song-of-deborah/0"));
    var primaryLabel = (lastRead && lastRead.work)
      ? "Resume " + titleCase(lastRead.title || lastRead.work)
      : "Start reading";

    var jumpBox = el("input", {
      type: "search", class: "home-jump-input",
      "aria-label": "Go to a book, chapter, verse, or search",
      placeholder: "Jump to a verse or search — John 3:16, 1 En 6, Cana",
      autocomplete: "off", spellcheck: "false"
    });
    var jumpSays = el("div", { class: "home-jump-says", role: "status" });
    var jumpForm = el("form", {
      class: "home-jump",
      onsubmit: function (e) {
        e.preventDefault();
        var q = jumpBox.value.trim();
        if (!q) return;
        jumpSays.textContent = "";
        var hits = resolveReference(manifest, q);
        if (!hits.length) {
          location.hash = "#/search?q=" + encodeURIComponent(q);
          return;
        }
        locateReference(hits).then(function (found) {
          if (!found.length) {
            location.hash = "#/search?q=" + encodeURIComponent(q);
            return;
          }
          if (found.length === 1) {
            var h = found[0];
            location.hash = "#/read/" + h.workId + "/" + h.idx +
                            (h.verse ? "?v=" + h.verse : "");
            return;
          }
          jumpSays.textContent = "";
          jumpSays.appendChild(el("span", { text: "That could be: " }));
          found.slice(0, 6).forEach(function (h, i) {
            if (i) jumpSays.appendChild(document.createTextNode(" · "));
            jumpSays.appendChild(el("a", {
              href: "#/read/" + h.workId + "/" + h.idx +
                    (h.verse ? "?v=" + h.verse : ""),
              text: titleCase(h.title) + (h.label ? " " + h.label : "")
            }));
          });
        });
      }
    }, [
      jumpBox,
      el("button", { class: "chip home-jump-go", type: "submit", text: "Go" })
    ]);

    /* Punchy, complete hero — never clamped or cut off on mobile or desktop. */
    wrap.appendChild(el("section", { class: "hero" }, [
      el("p", { class: "hero-kicker", text: "Free chronological library · No ads · No account" }),
      el("h1", { text: "Every text, as it was written — or as a story." }),
      el("p", {
        class: "lede",
        text: "The Bible, 1 Enoch, and 174 ancient works, in four ways to read. Free forever, with tap-to-define words, maps, and audio."
      }),
      heroPerspectives(asStory),
      el("div", { class: "hero-actions" }, [
        el("a", { class: "hero-btn hero-btn-primary", href: primaryHref, text: primaryLabel }),
        el("a", { class: "hero-btn", href: "#/ask", text: "Ask a Question" }),
        el("a", { class: "hero-btn", href: "/places/", text: "Explore 120 Places",
          "data-track": "home_chip", "data-src": "places" }),
        el("button", { type: "button", class: "hero-tour-link", "data-tour": "1",
          text: "30-second tour" })
      ]),
      el("div", { class: "hero-quick" }, [
        jumpForm,
        jumpSays,
        el("div", { class: "hero-starters" }, [
          el("span", { class: "hero-starters-label", text: "Try:" }),
          el("a", { class: "chip", href: "#/read/john/2/v16", text: "John 3:16" }),
          el("a", { class: "chip", href: "#/ask/" + encodeURIComponent("What happened at Cana?"),
            text: "What happened at Cana?" }),
          el("a", { class: "chip", href: "/enoch/", text: "1 Enoch",
            "data-track": "home_chip", "data-src": "enoch" }),
          el("a", { class: "chip", href: "#/read/the-song-of-deborah/0", text: "Song of Deborah" }),
          el("a", { class: "chip", href: "/read/the-book-of-the-covenant/",
            text: "Book of the Covenant", "data-track": "home_chip",
            "data-src": "book-of-the-covenant" })
        ])
      ])
    ]));

    /* Featured: The Book of the Covenant. In the seven days to Dec 24, 2026
       its pages were about a third of the site's page loads, so it is given
       a card of its own straight after the hero. The link is a plain page,
       so a crawler can follow it too. */
    if (location.protocol !== "file:") {
      wrap.appendChild(el("section", { class: "home-featured", "aria-labelledby": "home-featured-heading" }, [
        el("article", { class: "featured-card" }, [
          el("p", { class: "hub-kicker", text: "Featured · Ethiopian canon · 51 sections" }),
          el("h2", { id: "home-featured-heading", class: "hub-card-title", text: "The Book of the Covenant" }),
          el("p", { class: "hub-copy", text:
            "The risen Jesus speaks to the eleven apostles in Galilee, about faith, " +
            "the resurrection and what is to come. It is the second book of the " +
            "Mets'hafe Kidan, known elsewhere as the Epistle of the Apostles, " +
            "in M. R. James's 1924 English. Free to read, and read aloud." }),
          el("div", { class: "hub-chips" }, [
            el("a", { class: "chip", href: "/read/the-book-of-the-covenant/", text: "Read The Book of the Covenant",
              "data-track": "home_chip", "data-src": "book-of-the-covenant-featured" }),
            el("a", { class: "chip", href: "/read/the-book-of-the-covenant/1/", text: "Start at Section 1",
              "data-track": "home_chip", "data-src": "book-of-the-covenant-start" })
          ])
        ])
      ]));
    }

    /* Everything a visitor stays for — four scannable feature cards. */
    if (location.protocol !== "file:") {
      /* --8<-- hero: start --8<-- */
      var canonsSummary = el("p", {
        class: "lede",
        text: "The Jewish, Protestant, Catholic and Eastern Orthodox canons " +
          "complete, and the Ethiopian all but four books that survive in " +
          "no public-domain English — with tap-to-define words, built-in " +
          "Listen audio (recorded where available; " +
          "the rest are read by the device), and a 2,655-episode podcast."
      });
      /* --8<-- hero: end --8<-- */

      var chipLink = function (href, label, src) {
        var attrs = { class: "chip", href: href, text: label };
        if (src) { attrs["data-track"] = "home_chip"; attrs["data-src"] = src; }
        return el("a", attrs);
      };

      wrap.appendChild(el("section", { class: "home-hub", "aria-labelledby": "home-hub-heading" }, [
        el("div", { class: "home-hub-head" }, [
          el("h2", { id: "home-hub-heading", text: "Everything worth staying for" }),
          el("p", { class: "muted", text: "Read, listen, map real places, and trace ideas across 174 ancient texts." })
        ]),
        el("div", { class: "home-hub-grid" }, [
          el("article", { class: "hub-card" }, [
            el("p", { class: "hub-kicker", text: "174 works · 2,655 chapters" }),
            el("h3", { class: "hub-card-title", text: "Chronological library & audio" }),
            canonsSummary,
            el("div", { class: "hub-chips" }, [
              chipLink("/podcast/", "Audio Podcast (2,655)", "podcast"),
              chipLink("/contents/", "Full Contents", "contents"),
              chipLink("#/canons", "Compare Canons")
            ])
          ]),
          el("article", { class: "hub-card" }, [
            el("p", { class: "hub-kicker", text: "120 mapped places" }),
            el("h3", { class: "hub-card-title", text: "Interactive Bible places & journeys" }),
            el("p", { class: "hub-copy", text:
              "See where biblical places sit today, how certain each site is, and every chapter that names it — plus Paul’s missionary journeys." }),
            el("div", { class: "hub-chips" }, [
              chipLink("/places/", "All 120 Places", "places"),
              chipLink("/journeys/paul/", "Paul’s Journeys", "journeys-paul"),
              chipLink("/places/bethlehem/", "Bethlehem", "place-bethlehem"),
              chipLink("/places/cana/", "Cana", "place-cana"),
              chipLink("/places/athens/", "Athens", "place-athens"),
              chipLink("/places/philippi/", "Philippi", "place-philippi"),
              chipLink("/places/jericho/", "Jericho", "place-jericho"),
              chipLink("/places/mount-sinai/", "Mount Sinai", "place-mount-sinai")
            ])
          ]),
          el("article", { class: "hub-card" }, [
            el("p", { class: "hub-kicker", text: "Study tools" }),
            el("h3", { class: "hub-card-title", text: "Ask a question, follow a thread" }),
            el("p", { class: "hub-copy", text:
              "Ask plain-English questions across 40,867 numbered verses, trace themes across centuries, or explore the chronological timeline." }),
            el("div", { class: "hub-chips" }, [
              chipLink("#/ask", "Ask a Question"),
              chipLink("/threads/", "Threads", "threads"),
              chipLink("/timeline/", "Timeline", "timeline"),
              chipLink("/stories/", "Stories", "stories"),
              chipLink("#/search", "Search")
            ])
          ]),
          el("article", { class: "hub-card" }, [
            el("p", { class: "hub-kicker", text: "Featured deep dives" }),
            el("h3", { class: "hub-card-title", text: "Where readers spend the most time" }),
            el("p", { class: "hub-copy", text:
              "Jump straight into the ancient texts people ask about most — complete with introductions, cross-references, and full free text." }),
            el("div", { class: "hub-chips" }, [
              chipLink("/enoch/", "1 Enoch Hub", "enoch"),
              chipLink("/enoch/quoted-in-the-bible/", "Where 1 Enoch Is Quoted", "enoch-quoted"),
              chipLink("/enoch-reading-plan/", "Enoch Reading Plan", "enoch-plan"),
              chipLink("/read/the-book-of-the-covenant/", "Book of the Covenant", "book-of-the-covenant")
            ])
          ])
        ])
      ]));
    }

    if (asStory) {
      var genesis = workById(manifest, "genesis");
      wrap.appendChild(el("p", { class: "start-here" }, [
        el("span", { class: "start-here-kicker", text: "Begin here" }),
        el("a", {
          class: "start-here-title",
          href: "#/read/genesis/0",
          text: genesis ? titleCase(genesis.title).replace(/\s*\([^)]*\)\s*$/, "") : "Genesis"
        }),
        el("span", { class: "start-here-why",
          text: "The story opens on creation." })
      ]));
    } else if (opening) {
      wrap.appendChild(el("p", { class: "start-here" }, [
        el("span", { class: "start-here-kicker", text: "Begin here" }),
        el("a", {
          class: "start-here-title",
          href: "#/read/" + opening.work.id + "/0",
          text: titleCase(opening.work.title).replace(/\s*\([^)]*\)\s*$/, "")
        }),
        el("span", { class: "start-here-why",
          text: "It opens with a war poem, not with Genesis." })
      ]));
    }

    var signupForm = location.protocol === "file:" ? null :
      el("form", { class: "signup signup-home", method: "post", action: "/api/subscribe" }, [
        el("h2", { text: "One chapter by email, each week" }),
        el("p", { class: "muted", text:
          "Every Sunday morning, the next chapter of the Enoch reading plan, from 1 Enoch 1: " +
          "a link and its opening lines. Nothing else, and you can unsubscribe anytime in one click." }),
        el("input", { type: "hidden", name: "from", value: "home" }),
        el("label", { class: "hp", "aria-hidden": "true" }, ["Leave this empty ",
          el("input", { type: "text", name: "website", tabindex: "-1", autocomplete: "off" })]),
        el("div", { class: "signup-row" }, [
          el("label", { for: "home-signup-email", class: "sr", text: "Email address" }),
          el("input", { id: "home-signup-email", type: "email", name: "email", required: true, maxlength: "254",
                        autocomplete: "email", inputmode: "email", placeholder: "you@example.com" }),
          el("button", { type: "submit", text: "Sign up" })
        ])
      ]);

    if (location.protocol !== "file:") {
      wrap.appendChild(el("section", { class: "home-community" }, [
        el("div", { class: "home-live-card" }, [
          el("p", { class: "hub-kicker", text: "24/7 live read-along" }),
          el("h2", { text: "Listen along live on YouTube" }),
          el("p", { class: "muted", text:
            "Our 24/7 broadcast reads through the chronological library chapter by chapter — drop in anytime." }),
          el("p", { class: "home-live-actions" }, [
            el("a", {
              class: "chip",
              href: "https://www.youtube.com/@thebookandme",
              target: "_blank",
              rel: "noopener",
              text: "Watch 24/7 Live ↗"
            })
          ]),
          el("p", { class: "home-support-note muted", html:
            'Free forever, with no ads or paywalls. Help keep it running: ' +
            '<a href="/support/" data-track="support_click" data-src="home">become a supporter</a>, ' +
            'or pick up an optional $3 PDF study guide — the ' +
            '<a href="/guide/" data-track="guide_click" data-src="home">Bible Geography Map Guide</a> ' +
            'or <a href="/guide/#enoch-companion" data-track="guide_click" data-src="home-enoch">Book of Enoch Companion</a>.' })
        ]),
        signupForm
      ]));
    }

    var eras = manifest.sections.filter(function (s) { return !!s.roman; }).length;

    var stats = el("div", { class: "stats" });
    [[t.works, "works"], [t.chapters, "chapters"], [t.verses, "numbered verses"],
     [t.words, "words"], [eras, "eras, before the collections"]]
      .forEach(function (p) {
        stats.appendChild(el("div", { class: "stat" }, [
          el("b", { text: fmt(p[0]) }), el("span", { text: p[1] })
        ]));
      });

    var findSlot = el("div");
    wrap.appendChild(findSlot);
    var timelineSlot = el("div");
    wrap.appendChild(timelineSlot);

    wrap.appendChild(stats);

    var todaySlot = el("div");
    wrap.appendChild(todaySlot);
    todaysPassage(manifest, function (found) {
      if (found && todaySlot.isConnected) {
        todaySlot.appendChild(passageCard(manifest, found));
      }
    });

    wrap.appendChild(el("section", { class: "threads-hero" }, [
      el("h2", { text: "Reading the same idea across the centuries" }),
      el("p", { class: "muted", text:
        "Follow a theme from the oldest poems through the exile, the apocalypses and the letters — " +
        "or ask your own question across the whole library." }),
      el("p", {}, [
        el("a", { class: "chip", href: "#/threads", text: "Explore Threads" }),
        " ",
        el("a", { class: "chip", href: "#/ask", text: "Ask a Question" }),
        " ",
        el("a", { class: "chip", href: "#/timeline", text: "Compare Dates on the Timeline" })
      ])
    ]));

    var filterSlot = el("div", { class: "home-filter-slot" });
    findSlot.appendChild(el("section", { class: "home-find" }, [
      el("div", { class: "home-library-head" }, [
        el("h2", { text: "Browse the library" }),
        el("p", { class: "muted", text: "Filter by canon or open any era below to start reading." })
      ]),
      filterSlot
    ]));

    timelineSlot.appendChild(el("div", { class: "toolbar" }, [orderToggle()]));
    timelineSlot.appendChild(el("p", { class: "muted", text: readingOrder() === "story"
      ? "Every chapter, once, in the order the story reaches it. A book the shelf never opens is set down at one moment of that story. A reading order, not a date."
      : "The same chapters can be read as one story. Nothing in the text changes." }));
    var line = el("div", { class: "timeline" });

    var filterSays = el("p", { class: "home-filter-says", role: "status" });

    function setOpen(era, on) {
      era.classList.toggle("open", on);
      var head = era.querySelector(".era-head");
      if (head) head.setAttribute("aria-expanded", on ? "true" : "false");
    }

    function applyFilter(ids, label) {
      var kept = 0;
      line.querySelectorAll(".era").forEach(function (era) {
        var any = 0;
        era.querySelectorAll(".work").forEach(function (a) {
          var on = !ids || ids[a.getAttribute("data-work")];
          a.hidden = !on;
          if (on) any++;
        });
        era.hidden = !any;
        setOpen(era, ids ? !!any
                         : store.get(era.getAttribute("data-era-key") ||
                                     ("era:" + era.getAttribute("data-era")),
                                     era.getAttribute("data-open-default") === "1"));
        kept += any;
      });
      line.classList.toggle("is-filtered", !!ids);
      if (!ids) {
        filterSays.textContent = "";
        return;
      }
      filterSays.textContent = kept + (kept === 1 ? " work" : " works") +
        " in " + label + (readingOrder() === "story"
          ? ", in the order the story reaches them."
          : ", in the order they were written.");
    }

    if (readingOrder() === "story") {
      line.appendChild(el("p", { class: "loading", text: "Loading the story\u2026" }));
      getJSON("story-order.json").then(function (order) {
        if (!line.isConnected) return;
        paintStoryLine(line, manifest, order);
      }).catch(function () {
        if (!line.isConnected) return;
        line.innerHTML = "";
        line.appendChild(el("p", { class: "empty", text: "The story order could not be loaded." }));
      });
    } else {
    manifest.sections.forEach(function (s) {
      if (!s.works.length) return;
      var isCollection = !s.roman;
      /* Section I opens on a first visit, because a wall of shut eras is a
         table of contents you have to tap before you see a book. The rest
         stay shut. A stored choice wins either way, so somebody who closed
         it keeps it closed. */
      var defaultOpen = s.roman === "I";
      var openState = store.get("era:" + s.id, defaultOpen);

      var body = el("div", { class: "era-body" });
      /* The era intros used to print here: two scholarly paragraphs above
         every list of books. They are still in the manifest, and they still
         belong on the method page; on this page they were the thing you had
         to scroll past to reach the works. */

      var grid = el("div", { class: "works" });
      s.works.forEach(function (w) {
        var noteOnly = w.chapters === 0;
        var meta = noteOnly
          ? "described, no text in the sources"
          : w.chapters + (w.chapters === 1 ? " chapter" : " chapters");
        grid.appendChild(el("a", {
          class: "work" + (noteOnly ? " note-only" : ""),
          href: "#/read/" + w.id + "/0",
          // What the canon filter matches on, so filtering is a lookup
          // rather than a re-render of the whole timeline.
          "data-work": w.id
        }, [
          el("span", { class: "work-title", text: titleCase(w.title) }),
          el("span", { class: "work-meta", text: meta })
        ]));
      });
      body.appendChild(grid);

      var era = el("div", {
        class: "era" + (openState ? " open" : ""),
        "data-collection": isCollection ? "1" : "0",
        // So clearing the filter can put this era back the way the reader
        // had it, rather than leaving it forced open.
        "data-era": s.id,
        "data-open-default": defaultOpen ? "1" : "0"
      });

      var head = el("button", {
        class: "era-head",
        "aria-expanded": openState ? "true" : "false",
        onclick: function () {
          var now = !era.classList.contains("open");
          era.classList.toggle("open", now);
          head.setAttribute("aria-expanded", now ? "true" : "false");
          store.set("era:" + s.id, now);
        }
      }, [
        el("span", { class: "era-num", text: s.roman || "＋" }),
        el("span", { class: "era-name", text: titleCase(s.name || s.title) }),
        s.dates ? el("span", { class: "era-date", text: s.dates }) : null,
        el("span", { class: "era-count", text: s.works.length + " works" })
      ]);

      era.appendChild(head);
      era.appendChild(body);
      line.appendChild(era);
    });
    }

    timelineSlot.appendChild(line);

    var sel = el("select", {
      class: "home-filter-select", "aria-label": "Show only one canon or division",
      onchange: function (e) {
        var id = e.target.value;
        if (!id || !built) { applyFilter(null, ""); return; }
        var c = built.table[id];
        if (!c) { applyFilter(null, ""); return; }
        var ids = {};
        c.works.forEach(function (w) { ids[w] = 1; });
        applyFilter(ids, c.title);
      }
    });
    sel.appendChild(option("", "The whole library — 174 works", true));

    var filterBox = el("div", { class: "home-filter is-waiting" }, [
      el("label", { class: "home-filter-label", text: "Show" }), sel
    ]);

    var built = null, filling = null;
    function fillCanons() {
      if (filling) return filling;
      filling = getJSON("canon.json").then(function (canon) {
        built = buildCollections(manifest, canon);
        if (!built || !built.order.length) throw new Error("no collections");

        var groups = [
          ["Canons", ["canon", "testament"]],
          ["Divisions", ["division"]]
        ];
        groups.forEach(function (g) {
          var box = el("optgroup", { label: g[0] });
          built.order.forEach(function (id) {
            var c = built.table[id];
            if (!c || g[1].indexOf(c.kind) === -1) return;
            box.appendChild(option(id, c.title + " · " + c.works.length));
          });
          if (box.childNodes.length) sel.appendChild(box);
        });
        filterBox.classList.remove("is-waiting");
      }).catch(function () {
        // No canons to offer, so no control claiming to offer them.
        if (filterBox.parentNode) filterBox.parentNode.removeChild(filterBox);
      });
      return filling;
    }

    // Whichever way the reader arrives at it. pointerenter catches the hand
    // on its way to the control, so on a mouse the options are usually there
    // before it is clicked; focus covers keyboard and touch.
    sel.addEventListener("pointerenter", fillCanons);
    sel.addEventListener("focus", fillCanons);
    sel.addEventListener("mousedown", fillCanons);

    filterSlot.appendChild(filterBox);
    filterSlot.appendChild(filterSays);

    return wrap;
  }

  /* ================================================================
     CONTENTS — chronological or canonical
     ================================================================ */

  function viewContents(manifest, canon) {
    var wrap = el("div", { class: "wrap" });
    wrap.appendChild(el("h1", { text: "Contents" }));
    wrap.appendChild(el("p", {
      class: "lede",
      text: "The same library, sorted three ways. Chronological is the order " +
            "the books were written. As a story is every chapter in the order " +
            "the events are told. Canonical is the order a printed Bible would use."
    }));

    var mode = store.get("contents-mode", "chrono");
    var body = el("div");

    var seg = el("div", { class: "seg" });
    [["chrono", "Chronological"], ["story", "As a story"], ["canon", "Canonical"]].forEach(function (p) {
      seg.appendChild(el("button", {
        "aria-pressed": mode === p[0] ? "true" : "false",
        text: p[1],
        onclick: function () {
          mode = p[0];
          store.set("contents-mode", mode);
          Array.prototype.forEach.call(seg.children, function (b) {
            b.setAttribute("aria-pressed", b.textContent === p[1] ? "true" : "false");
          });
          render();
        }
      }));
    });
    wrap.appendChild(el("div", { class: "toolbar" }, [seg]));
    wrap.appendChild(body);

    var byId = {};
    manifest.sections.forEach(function (s) {
      s.works.forEach(function (w) { byId[w.id] = { w: w, s: s }; });
    });

    function render() {
      body.innerHTML = "";
      var table = el("table", { class: "grid" });

      if (mode === "chrono") {
        table.appendChild(el("thead", {}, [el("tr", {}, [
          el("th", { text: "Era" }), el("th", { text: "Work" }),
          el("th", { class: "num", text: "Chapters" }),
          el("th", { class: "num", text: "Words" })
        ])]));
        var tb = el("tbody");
        manifest.sections.forEach(function (s) {
          s.works.forEach(function (w) {
            tb.appendChild(el("tr", {}, [
              el("td", { class: "muted", text: s.roman || "—" }),
              el("td", {}, [el("a", { href: "#/read/" + w.id + "/0", text: titleCase(w.title) })]),
              el("td", { class: "num", text: w.chapters || "—" }),
              el("td", { class: "num", text: w.words ? fmt(w.words) : "—" })
            ]));
          });
        });
        table.appendChild(tb);
      } else if (mode === "story") {
        body.appendChild(el("p", { class: "loading", text: "Loading the story\u2026" }));
        loadStoryOrder().then(function (order) {
          if (!body.isConnected) return;
          body.innerHTML = "";
          var storyTable = el("table", { class: "grid" });
          storyTable.appendChild(el("thead", {}, [el("tr", {}, [
            el("th", { text: "When it happens" }),
            el("th", { text: "Work" }),
            el("th", { text: "Chapters" })
          ])]));
          var labels = {};
          order.eras.forEach(function (era) { labels[era.id] = era.label; });
          var tbStory = el("tbody");
          order.runs.forEach(function (run) {
            var meta = byId[run.work];
            tbStory.appendChild(el("tr", {}, [
              el("td", { class: "muted", text: labels[run.era] || run.era }),
              el("td", {}, [el("a", {
                href: "#/read/" + run.work + "/" + run.from,
                text: meta ? titleCase(meta.w.title) : run.work
              })]),
              el("td", { text: runLabel(run) })
            ]));
          });
          storyTable.appendChild(tbStory);
          body.appendChild(scroller(storyTable, "The story, scrollable sideways"));
        }).catch(function () {
          if (!body.isConnected) return;
          body.innerHTML = "";
          body.appendChild(el("p", { class: "empty", text: "The story order could not be loaded." }));
        });
        return;
      } else {
        table.appendChild(el("thead", {}, [el("tr", {}, [
          el("th", { text: "Book" }), el("th", { text: "Division" }),
          el("th", { text: "Where it sits here" }), el("th", { text: "Read" })
        ])]));
        var tb2 = el("tbody");
        canon.books.forEach(function (b) {
          var eras = b.works.map(function (id) {
            return byId[id] ? (byId[id].s.roman || "—") : null;
          }).filter(Boolean);
          var links = el("td");
          if (!b.works.length) {
            links.appendChild(el("span", { class: "muted", text: "not in this volume" }));
          } else {
            b.works.forEach(function (id, i) {
              if (i) links.appendChild(document.createTextNode(" · "));
              var m = byId[id];
              links.appendChild(el("a", {
                href: "#/read/" + id + "/0",
                text: m ? titleCase(m.w.title).replace(/\s*\(.*\)$/, "") : id
              }));
            });
          }
          tb2.appendChild(el("tr", {}, [
            el("td", {}, [el("strong", { text: b.name })]),
            el("td", { class: "muted", text: b.division }),
            el("td", { class: "muted", text: eras.length ? "Section " + eras.join(", ") : "—" }),
            links
          ]));
        });
        table.appendChild(tb2);
      }
      body.appendChild(scroller(table, "Contents, scrollable sideways"));
    }

    render();
    return wrap;
  }

  /* ================================================================
     READER
     ================================================================ */

  function viewRead(manifest, workId, chapterIdx, anchor) {
    var meta = null, section = null;
    manifest.sections.forEach(function (s) {
      s.works.forEach(function (w) { if (w.id === workId) { meta = w; section = s; } });
    });
    if (!meta) {
      setTitle("No such work");
      return el("div", { class: "wrap" }, [
        el("div", { class: "crumbs" }, [
          el("a", { href: "#/", text: "Timeline" }),
          document.createTextNode(" → "),
          el("span", { text: "Not found" })
        ]),
        el("h1", { text: "No such work" }),
        el("p", { class: "empty", text: workId
          ? "Nothing in this volume is filed under “" + workId + "”. It may " +
            "have been renamed, or the link may have been mistyped."
          : "That link does not name a work to open." }),
        el("p", {}, [
          el("a", { class: "chip", href: "#/contents", text: "Everything in the volume" }),
          document.createTextNode(" "),
          el("a", { class: "chip", href: "#/search", text: "Search the text" })
        ])
      ]);
    }

    var wrap = el("div", { class: "wrap" });
    var head = el("div", { class: "reader-head" });

    if (readingOrder() === "story") {
      head.appendChild(el("div", { class: "crumbs" }, [
        el("a", { href: "#/", text: "As a story" }),
        document.createTextNode(" \u2192 "),
        el("a", {
          href: "#/read/" + workId + "/" + (chapterIdx | 0),
          text: "Written order",
          onclick: function (e) {
            e.preventDefault();
            store.set("reading-order", "written");
            route();
          }
        })
      ]));
    } else {
    var crumbEra = (section.roman ? "Section " + section.roman + ". " : "") +
                   titleCase(section.name || section.title) +
                   (section.dates ? " \u00b7 " + section.dates : "");
    head.appendChild(el("div", { class: "crumbs" }, [
      el("a", { href: "#/", text: "Timeline" }),
      document.createTextNode(" \u2192 "),
      el("span", { class: "crumb-era", title: crumbEra, text: crumbEra })
    ]));
    }
    head.appendChild(el("h1", { text: titleCase(meta.title) }));
    /* Where this work falls in the order the volume exists to show. Only the
       dated eras are in that order -- the collections after them are grouped
       by author or book -- so a work in one of those gets no meter rather
       than a number that means something else. */
    if (readingOrder() !== "story" && section.roman) {
      var seen = 0, ofN = 0;
      manifest.sections.forEach(function (sec) {
        if (!sec.roman) return;
        sec.works.forEach(function (w) {
          ofN++;
          if (w.id === workId) seen = ofN;
        });
      });
      if (seen) {
        var pct = Math.max(2, Math.round(seen / ofN * 100));
        var label = "Work " + seen + " of " + ofN + " in the order written";
        var fill = el("span", { class: "order-meter-fill" });
        fill.style.width = pct + "%";      // CSSOM, so no inline-style rule applies
        head.appendChild(el("div", { class: "order-meter" }, [
          el("span", { class: "order-meter-bar", role: "img", "aria-label": label }, [fill]),
          el("span", { class: "order-meter-text", text: label })
        ]));
      }
    }
    /* The chapter picker and the work's notes go in boxes of their own so
       that arranging them below is moving two nodes rather than four, and so
       that putting them back is an insertBefore against an anchor that has
       not itself moved. */
    var chapterNav = el("div", { class: "chapter-nav" });
    head.appendChild(chapterNav);
    wrap.appendChild(head);

    var body = el("div");
    wrap.appendChild(body);
    body.appendChild(el("p", { class: "loading", text: "Loading…" }));

    var storyPromise = readingOrder() === "story" ? loadStoryOrder() : Promise.resolve(null);
    Promise.all([
      getJSON("works/" + workId + ".json"),
      storyPromise,
      getJSON("chapter-intros/" + workId + ".json").catch(function () {
        return { chapters: {}, works: {}, notes: {} };
      })
    ]).then(function (loaded) {
      var work = loaded[0];
      var storyOrder = loaded[1];
      var authoredIntros = loaded[2] || { chapters: {}, works: {}, notes: {} };
      body.innerHTML = "";

      var workNotes = el("div", { class: "work-notes" });
      body.appendChild(workNotes);

      if (meta.note && meta.note.length) {
        /* A work carrying a caution is being corrected, not annotated: the
           note above its text is the sentence saying this is not the book you
           came for. Marked so it reads as one. */
        var nb = el("div", { class: "note-block" +
                                    (meta.caution ? " is-caution" : "") });
        meta.note.forEach(function (p) { nb.appendChild(el("p", { text: p })); });
        workNotes.appendChild(nb);
      }

      if (meta.positions) {
        workNotes.appendChild(positionsPanel(meta.positions));
      }

      if (!work.chapters.length) {
        setTitle(titleCase(meta.title));
        body.appendChild(el("p", {
          class: "empty",
          text: "This work is described in the volume but no text was available " +
                "from a public-domain source. See the accuracy report for why."
        }));
        listeningDeadEnd();
        return;
      }

      var asked = chapterIdx | 0;
      var idx = Math.max(0, Math.min(asked, work.chapters.length - 1));
      var place = storyOrder ? storyPlace(storyOrder, workId, idx) : null;
      var chapter = work.chapters[idx];

      /* The static chapter pages carry these original introductions, but the
         hash-routed reader replaces their HTML. Rebuild the same authored
         material from the same source data so readers do not lose it after
         the app takes over. Chapter notes take precedence; the introduction
         catalogue fills the remaining gaps. */
      var chapterAddress = (meta.slugs || [])[idx] || String(idx + 1);
      var chapterKey = workId + "/" + chapterAddress;
      var authoredChapter = (authoredIntros.notes || {})[chapterAddress] ||
        ((authoredIntros.chapters || {})[chapterAddress] || null);
      function introBlock(note, kind, heading) {
        if (!note) return null;
        var paras = Array.isArray(note.paras) ? note.paras : [];
        var intro = String(note.intro || "").trim();
        if (!intro && !paras.length) return null;
        var block = el("section", {
          class: "note-block " + kind,
          "aria-label": heading
        });
        block.appendChild(el("h2", { text: heading }));
        if (intro) block.appendChild(el("p", { text: intro }));
        paras.forEach(function (p) {
          if (String(p || "").trim()) block.appendChild(el("p", { text: p }));
        });
        var places = (note.places || []).filter(function (p) {
          return p && p.name && p.note;
        });
        if (places.length) {
          block.appendChild(el("h3", { text: "Places in this chapter" }));
          var list = el("ul", { class: "place-notes" });
          places.forEach(function (p) {
            list.appendChild(el("li", {}, [
              el("strong", { text: p.name + ". " }),
              document.createTextNode(p.note)
            ]));
          });
          block.appendChild(list);
        }
        var links = (note.links || []).filter(function (link) {
          return link && typeof link.href === "string" &&
            link.href.charAt(0) === "/" && link.href.indexOf("//") !== 0 &&
            link.label;
        });
        if (links.length) {
          var related = el("p", { class: "intro-links" });
          related.appendChild(document.createTextNode("Related: "));
          links.forEach(function (link, i) {
            if (i) related.appendChild(document.createTextNode(" · "));
            related.appendChild(el("a", { href: link.href, text: link.label }));
          });
          block.appendChild(related);
        }
        return block;
      }
      var chapterIntro = introBlock(authoredChapter, "chapter-intro", "About this chapter");
      if (chapterIntro) workNotes.appendChild(chapterIntro);
      if (idx === 0) {
        var workIntro = (authoredIntros.works || {})[workId];
        var aboutWork = introBlock(workIntro, "book-about", "About this work");
        if (aboutWork) workNotes.appendChild(aboutWork);
      }

      if (idx !== asked) {
        history.replaceState(null, "", "#/read/" + workId + "/" + idx +
                             (anchor ? "/" + anchor : ""));
      }

      /* 2,655 chapters used to share one title. This is the one place a
         browser records where you have been, and the one thing a screen
         reader says when a page arrives. */
      setTitle(chapterHeading(meta.title, chapter.label));

      store.set("last", { work: workId, chapter: idx, title: meta.title });
      refreshResume();

      // Psalms is a 150-button grid to scroll through. Past about forty
      // chapters, hunting stops being viable and you need to just say a number.
      if (work.chapters.length > 40) {
        var jump = el("form", {
          class: "chapter-jump",
          onsubmit: function (e) {
            e.preventDefault();
            var n = parseInt(field.value, 10);
            if (!n || n < 1 || n > work.chapters.length) {
              announce("Enter a number between 1 and " + work.chapters.length);
              return;
            }
            location.hash = "#/read/" + workId + "/" + (n - 1);
          }
        });
        var field = el("input", {
          type: "number", min: "1", max: String(work.chapters.length),
          placeholder: "1–" + work.chapters.length,
          "aria-label": "Jump to a chapter of " + titleCase(meta.title) +
                        ", between 1 and " + work.chapters.length
        });
        jump.appendChild(field);
        jump.appendChild(el("button", { class: "chip", type: "submit", text: "Go" }));
        chapterNav.appendChild(jump);
      }

      if (work.chapters.length > 1) {
        var strip = el("div", { class: "chapter-strip" });
        var hereLink = null;
        work.chapters.forEach(function (c, i) {
          var a = el("a", {
            href: "#/read/" + workId + "/" + i,
            "aria-current": i === idx ? "true" : null,
            title: c.label,
            text: c.n === null || c.n === undefined
              ? c.label.replace(/^.*?(\d+).*$/, "$1") || "·"
              : String(c.n)
          });
          if (i === idx) hereLink = a;
          strip.appendChild(a);
        });
        chapterNav.appendChild(strip);

        if (hereLink) {
          setTimeout(function () {
            if (!strip.isConnected) return;
            var want = hereLink.offsetTop -
                       (strip.clientHeight - hereLink.offsetHeight) / 2;
            strip.scrollTop = Math.max(0, want);
          }, 0);
        }
      }

      var perLine = store.get("verse-per-line", false);
      var size = store.get("reader-size", 1.075);
      var reader = el("div", { class: "reader" + (perLine ? " verse-per-line" : "") });
      document.documentElement.style.setProperty("--reader-size", size + "rem");

      var here = workId + "/" + idx;
      var marked = isSaved(here);

      var controls = el("div", { class: "reader-controls" }, [
        el("button", {
          class: "chip", "aria-pressed": marked ? "true" : "false",
          text: marked ? "★ Chapter saved" : "☆ Save chapter",
          title: "Keep this whole chapter in your saved list",
          onclick: function (e) {
            marked = toggleSave({
              id: here, kind: "chapter", work: workId,
              workTitle: meta.title, chapter: idx, label: chapter.label
            });
            e.currentTarget.textContent = marked ? "★ Chapter saved" : "☆ Save chapter";
            e.currentTarget.setAttribute("aria-pressed", marked ? "true" : "false");
          }
        }),
        /* Opened in place rather than on the diary page. This is the moment
           somebody wants to write about what they have just read, and
           sending them to another route to do it loses the thought on the
           way. The reference is filled in because they are standing in it. */
        el("button", {
          class: "chip", "aria-expanded": "false",
          text: "✎ Diary",
          title: "Keep a diary entry about this chapter",
          onclick: function (e) {
            var btn = e.currentTarget;
            var open = btn.getAttribute("aria-expanded") === "true";
            var existing = document.getElementById("chapter-diary");
            if (open) {
              if (existing) existing.remove();
              btn.setAttribute("aria-expanded", "false");
              return;
            }
            var box = el("div", { class: "diary-inline", id: "chapter-diary" }, [
              diaryForm({
                work: workId, chapter: idx,
                workTitle: meta.title,
                title: chapter.label || (meta.title + " " + idx)
              }, function () {
                var done = document.getElementById("chapter-diary");
                if (done) {
                  done.innerHTML = "";
                  done.appendChild(el("p", { class: "diary-kept" }, [
                    "Kept. ",
                    el("a", { href: "#/diary", text: "Read your diary" })
                  ]));
                }
                btn.setAttribute("aria-expanded", "false");
              })
            ]);
            controls.parentNode.insertBefore(box, controls.nextSibling);
            btn.setAttribute("aria-expanded", "true");
            var first = box.querySelector("textarea");
            if (first) first.focus();
          }
        }),
        el("button", {
          class: "chip", "aria-pressed": perLine ? "true" : "false",
          text: "One verse per line",
          onclick: function (e) {
            perLine = !perLine;
            store.set("verse-per-line", perLine);
            reader.classList.toggle("verse-per-line", perLine);
            e.currentTarget.setAttribute("aria-pressed", perLine ? "true" : "false");
          }
        }),
        el("button", {
          class: "chip", text: "A−", title: "Smaller text",
          onclick: function () {
            size = Math.max(0.85, Math.round((size - 0.075) * 1000) / 1000);
            store.set("reader-size", size);
            document.documentElement.style.setProperty("--reader-size", size + "rem");
          }
        }),
        el("button", {
          class: "chip", text: "A+", title: "Larger text",
          onclick: function () {
            size = Math.min(1.6, Math.round((size + 0.075) * 1000) / 1000);
            store.set("reader-size", size);
            document.documentElement.style.setProperty("--reader-size", size + "rem");
          }
        })
      ]);
      body.appendChild(controls);
      // The chapter's rubric goes on the leaf it heads, not above it: in a
      // codex the heading is part of the page, and the leaf is where this
      // volume draws the line between the text and the apparatus round it.
      var chapterTitle = el("h2", { class: "chapter-title", text: chapter.label });
      reader.appendChild(chapterTitle);
      (chapter.subtitles || []).forEach(function (sub) {
        reader.appendChild(el("h3", { class: "chapter-subtitle", text: sub }));
      });

      // What the narrator will read, in the order it appears, pointing at the
      // very nodes just rendered so the highlight lands on the visible text.
      // It opens with the heading the way a recording does — and names the
      // work as well on its first chapter, which is where one work has just
      // run on into the next.
      var passages = [{
        el: chapterTitle, node: null, unit: "heading", verse: null,
        text: (idx === 0 ? titleCase(meta.title) + ". " : "") + chapter.label + "."
      }];

      if (chapter.verses && chapter.verses.length) {
        var p = el("p");
        chapter.verses.forEach(function (v) {
          var span = el("span", {
            class: "v" + (isSaved(workId + "/" + idx + "/v" + v.v) ? " is-saved" : ""),
            id: "v" + v.v
          });
          // The verse number is the one control per verse: it opens the
          // actions rather than adding a second tab stop to every verse.
          // Psalm 119 would otherwise contribute 176 extra of them.
          var vbtn = el("button", {
            class: "vnum",
            text: String(v.v),
            "aria-label": "Verse " + v.v + " of " + chapter.label +
                          ", open verse actions",
            "aria-expanded": "false",
            onclick: function (e) {
              e.stopPropagation();
              if (nar.on && nar.ctx && nar.ctx.work === workId &&
                  nar.ctx.chapter === idx) {
                listenFromVerse(v.v);
                return;
              }
              verseMenu(e.currentTarget, {
                work: workId, workTitle: meta.title, chapter: idx,
                label: chapter.label, v: v.v, t: versePlain(v),
                opening: chapter.verses, paras: chapter.paras,
                note: (work.note && work.note[0]) || "",
                slug: (meta.slugs && meta.slugs[idx]) || String(idx)
              });
            }
          });
          /* The button does two things, so it says which one it is about to
             do. Kept in step by the same call that shows and hides the
             player, rather than by touching every verse on every tick. */
          vbtn.setAttribute("data-verse-label",
                            "Verse " + v.v + " of " + chapter.label);
          span.appendChild(vbtn);
          var textNode = document.createTextNode(v.t + " ");
          span.appendChild(textNode);
          passages.push({ el: span, node: textNode, text: v.t, verse: v.v });
          (v.alts || []).forEach(function (alt) {
            span.appendChild(el("span", { class: "siglum", "aria-hidden": "true" }, [
              document.createTextNode("G"),
              el("sup", { text: "g" })
            ]));
            span.appendChild(document.createTextNode(" "));
            var altNode = document.createTextNode(alt.t + " ");
            span.appendChild(altNode);
            passages.push({ el: span, node: altNode, text: alt.t, verse: v.v });
          });
          p.appendChild(span);
        });
        reader.appendChild(p);
      } else {
        (chapter.paras || []).forEach(function (t) {
          var para = el("p", { text: t });
          reader.appendChild(para);
          passages.push({ el: para, node: para.firstChild, text: t,
                          verse: null, unit: "paragraph" });
        });
      }
      body.appendChild(reader);

      /* After the chapter is rendered, because the underlines are Ranges
         over the text nodes in `passages`. The legend goes under the
         controls; the switch for dictionary underlines joins them. */
      var legend = discoverChapter(passages, workId, idx, controls);
      /* On a phone the scripture has a height budget (tests/layout.test.js),
         and a row of its own for this cost about 50px of it. So there it
         rides on the chapter heading's line, which has the room, and costs
         none. Everywhere else it stays under the controls. */
      if (phone()) reader.insertBefore(legend, reader.firstChild);
      else controls.parentNode.insertBefore(legend, controls.nextSibling);

      var listenNext = idx < work.chapters.length - 1 ? idx + 1 : null;
      var listenWork = nextWorkAfter(manifest, workId);
      if (place) {
        if (place.next && place.next.work === workId) {
          listenNext = place.next.idx;
          listenWork = null;
        } else if (place.next) {
          listenNext = null;
          var follow = workById(manifest, place.next.work);
          listenWork = {
            id: place.next.work,
            title: follow ? follow.title : place.next.work,
            chapter: place.next.idx
          };
        } else {
          listenNext = null;
          listenWork = null;
        }
        var storyLabel = "Chapter " + fmt(place.at + 1) + " of " + fmt(place.count) + " in the story";
        var storyFill = el("span", { class: "order-meter-fill" });
        storyFill.style.width = Math.max(2, Math.round((place.at + 1) / place.count * 100)) + "%";
        var storyMeter = el("div", { class: "order-meter" }, [
          el("span", { class: "order-meter-bar", role: "img", "aria-label": storyLabel }, [storyFill]),
          el("span", { class: "order-meter-text", text: storyLabel })
        ]);
        head.insertBefore(storyMeter, chapterNav);
      }
      attachListening({
        work: workId, workTitle: meta.title, chapter: idx, label: chapter.label,
        next: listenNext,
        nextWork: listenWork
      }, passages, controls);

      // What actually survives, and where you can look at it. Nothing is
      // reproduced -- these objects are all rights reserved -- but linking is
      // always allowed, and the site already rests arguments on them.
      getJSON("manuscripts.json").then(function (ms) {
        var ids = (ms.works || {})[workId];
        if (!ids || !ids.length) return;

        var box = el("details", { class: "witnesses" });
        box.appendChild(el("summary", {
          role: "heading", "aria-level": "2",
          text: "What survives · " + ids.length +
                (ids.length === 1 ? " manuscript" : " manuscripts") }));

        ids.forEach(function (id) {
          var w = ms.witnesses[id];
          if (!w) return;
          box.appendChild(el("div", { class: "witness" }, [
            el("h3", {}, [
              el("a", { href: w.url, target: "_blank",
                        rel: "noopener noreferrer", text: w.name })
            ]),
            el("p", { class: "witness-when", text:
              w.date + " · " + w.found + " · " + w.where }),
            el("p", { class: "witness-holds", text: w.holds }),
            el("p", { class: "witness-why", text: w.why }),
            el("p", { class: "witness-rights", text: w.rights })
          ]));
        });
        body.insertBefore(box, body.firstChild);
      }).catch(function () {});

      // After the text rather than before it: the chapter is the thing, and
      // the geography is what you turn to once you have read it.
      body.appendChild(chapterMap(workId, idx, chapter.label));

      var src = manifest.sources && manifest.sources[meta.source];
      if (src) {
        body.appendChild(el("div", { class: "apparatus", html:
          "<strong>Text.</strong> " + esc(src.label) + ". " + esc(src.detail) }));
      }

      var pager = el("div", { class: "pager" });
      function pagerLink(dest, dir) {
        if (!dest) {
          pager.appendChild(el("span", { class: "spacer" }));
          return;
        }
        var same = dest.work === workId;
        var title = same
          ? work.chapters[dest.idx].label
          : titleCase((workById(manifest, dest.work) || { title: dest.work }).title);
        pager.appendChild(el("a", {
          href: "#/read/" + dest.work + "/" + dest.idx,
          text: dir === "prev" ? "\u2190 " + title : title + " \u2192"
        }));
      }
      if (place) {
        var leaves = (place.next && (place.next.work !== workId || place.next.idx !== idx + 1)) ||
                     (place.prev && (place.prev.work !== workId || place.prev.idx !== idx - 1));
        if (leaves) {
          body.appendChild(el("p", { class: "muted", text:
            "Next and previous follow the story. The chapter numbers above stay inside this book." }));
        }
        pagerLink(place.prev, "prev");
        pagerLink(place.next, "next");
      } else {
      if (idx > 0) {
        pager.appendChild(el("a", {
          href: "#/read/" + workId + "/" + (idx - 1),
          text: "\u2190 " + work.chapters[idx - 1].label
        }));
      } else pager.appendChild(el("span", { class: "spacer" }));
      if (idx < work.chapters.length - 1) {
        pager.appendChild(el("a", {
          href: "#/read/" + workId + "/" + (idx + 1),
          text: work.chapters[idx + 1].label + " \u2192"
        }));
      }
      }
      body.appendChild(pager);

      arrangeApparatus(body, chapterNav, workNotes);

      if (anchor) {
        var target = document.getElementById(anchor);
        if (target) {
          target.classList.add("target");
          target.scrollIntoView({ block: "center" });
        }
      }
    }).catch(function (e) {
      body.innerHTML = "";
      body.appendChild(el("p", { class: "empty", text: "Could not load this work: " + e.message }));
    });

    return wrap;
  }

  /* ---------------- who wrote this, and when ----------------
     Both traditions get the same heading style, the same box, the same
     space. The volume is *arranged* by the critical dating, so this panel
     is where the other reading gets stated in full rather than implied by
     its absence. */

  var GAP_TEXT = {
    none:   "broadly agreed",
    narrow: "they differ",
    wide:   "sharply divided"
  };


  /* --8<-- span: start --8<--
     The same two functions live in tools/dates.py as label() and describe(),
     because the static timeline page has to write these ranges out in a
     language the reader is not running. Two copies of a rule is two rules
     unless something checks, so tests/python/test_span_agreement.py runs this
     block in Node against the Python over a sample built out of the awkward
     cases: an open end, a range crossing the era boundary, a single year, an
     approximate one. If this block moves, move the markers with it. */
  function yearText(y) {
    return Math.abs(y) + (y < 0 ? " BCE" : " CE");
  }

  function spanText(sp) {
    if (!sp) return "no date given";
    var head = sp.approx ? "c. " : "";
    /* One end unstated. Printing the figure alone would turn "before c. 900
       BCE" into a claim that something was written in 900 BCE. */
    if (sp.open) return sp.open + " " + head + yearText(sp.to);
    if (sp.frm === sp.to) return head + yearText(sp.frm);
    if ((sp.frm < 0) === (sp.to < 0)) {
      return head + Math.abs(sp.frm) + "–" + yearText(sp.to);
    }
    return head + yearText(sp.frm) + " – " + yearText(sp.to);
  }
  /* --8<-- span: end --8<-- */

  /* How firm the span is, in the reader's terms rather than the parser's. */
  var SPAN_KIND = {
    explicit: "as dated",
    decade: "to the decade",
    century: "to the century",
    period: "to the period"
  };

  function dateCard(p) {
    var sp = p.span;
    if (!sp || (!sp.trad && !sp.crit)) return null;

    var card = el("div", { class: "datecard" });

    /* One scale for both bars, padded so a single-year position is still
       visible as something rather than as a hairline. */
    var ends = [];
    ["trad", "crit"].forEach(function (k) {
      if (sp[k]) { ends.push(sp[k].frm, sp[k].to); }
    });
    var lo = Math.min.apply(null, ends), hi = Math.max.apply(null, ends);
    var pad = Math.max(25, Math.round((hi - lo) * 0.08));
    lo -= pad; hi += pad;
    var at = function (y) { return ((y - lo) / (hi - lo)) * 100; };

    var scale = el("div", { class: "datescale" });
    [["trad", "Traditional"], ["crit", "Critical"]].forEach(function (pair) {
      var one = sp[pair[0]];
      var row = el("div", { class: "daterow " + pair[0] });
      row.appendChild(el("span", { class: "datelabel", text: pair[1] }));

      var track = el("div", { class: "datetrack" });
      if (one) {
        var bar = el("span", { class: "datebar " + one.kind });
        bar.style.left = at(one.frm) + "%";
        bar.style.width = Math.max(1.5, at(one.to) - at(one.frm)) + "%";
        bar.title = spanText(one) + " (" + (SPAN_KIND[one.kind] || one.kind) + ")";
        track.appendChild(bar);
      } else {
        track.appendChild(el("span", { class: "dateunknown",
                                       text: "names a person, not a date" }));
      }
      row.appendChild(track);
      row.appendChild(el("span", { class: "datespan", text: spanText(one) }));
      scale.appendChild(row);
    });
    card.appendChild(scale);

    /* The one number that says what the card is for. */
    var verdict;
    if (sp.apart === null || sp.apart === undefined) {
      verdict = "The two positions cannot be compared as dates: one of them " +
                "names a person rather than a time.";
    } else if (sp.apart === 0) {
      verdict = "The two datings overlap. This is a book the traditional and " +
                "critical positions agree about, whatever else they differ on.";
    } else {
      verdict = "The two datings are " + fmt(sp.apart) + " years apart at " +
                "their closest.";
    }
    card.appendChild(el("p", { class: "dateverdict", text: verdict }));

    card.appendChild(el("p", { class: "datecite", html:
      "Read from the two positions below, which carry the citations. How the " +
      "spans are derived, and what they are not: " +
      "<a href=\"#/method\">the dating method</a>. " +
      "<a href=\"#/accuracy\">Accuracy report</a>." }));

    return card;
  }

  /* The one place the phone layout is decided, so there is one answer to
     "where does the apparatus go" rather than one per block. 620px is the
     breakpoint the stylesheet already uses for the reading page. */
  var NARROW = window.matchMedia("(max-width: 620px)");

  function arrangeApparatus(body, chapterNav, workNotes) {
    /* Where each box sits on a wide screen, recorded before anything moves.
       Both anchors are nodes that stay put -- the picker's parent is the
       head and the notes' next sibling is the controls -- so putting them
       back cannot depend on the position of something that also moved. */
    var homes = [chapterNav, workNotes].map(function (node) {
      return { node: node, parent: node.parentNode, next: node.nextSibling };
    });

    var strip = chapterNav.querySelector(".chapter-strip");
    var jumpForm = chapterNav.querySelector(".chapter-jump");
    var fold = null;
    if (strip) {
      var count = strip.querySelectorAll("a").length;
      var openNow = store.get("chapters-open", false);
      fold = el("details", {
        class: "chapter-fold",
        open: openNow ? "" : null,
        ontoggle: function (e) { store.set("chapters-open", e.currentTarget.open); }
      }, [
        el("summary", { text: "Chapters (" + count + ")" })
      ]);
    }

    /* Both halves of the picker go inside the fold, so shut it is one line.
       Leaving the jump field outside kept a whole input row above the
       scripture and gave the fold nothing much to save. */
    function foldStrip(on) {
      if (!strip || !fold) return;
      if (on) {
        if (strip.parentNode !== fold) {
          if (jumpForm) fold.appendChild(jumpForm);
          fold.appendChild(strip);
          chapterNav.appendChild(fold);
        }
      } else if (fold.parentNode) {
        if (jumpForm) chapterNav.appendChild(jumpForm);
        chapterNav.appendChild(strip);
        fold.parentNode.removeChild(fold);
      }
    }

    function place() {
      foldStrip(NARROW.matches);
      if (NARROW.matches) {
        homes.forEach(function (h) {
          if (h.node === chapterNav) {
            h.parent.insertBefore(h.node, h.next);
          } else {
            body.appendChild(h.node);
          }
        });
      } else {
        homes.forEach(function (h) { h.parent.insertBefore(h.node, h.next); });
      }
    }

    place();

    /* Removed when the page is replaced, or every route change leaves another
       listener behind holding on to a body that is no longer on screen. */
    NARROW.addEventListener("change", place);
    apparatusOff.push(function () { NARROW.removeEventListener("change", place); });
  }

  /* Torn down by the router before it draws the next page. */
  var apparatusOff = [];

  function forgetApparatus() {
    apparatusOff.forEach(function (off) { off(); });
    apparatusOff = [];
  }

  function positionsPanel(p) {
    var open = store.get("positions-open", false);
    var wrap = el("div", { class: "positions" + (open ? " open" : "") });

    var head = el("button", {
      class: "positions-head",
      "aria-expanded": open ? "true" : "false",
      onclick: function () {
        var now = !wrap.classList.contains("open");
        wrap.classList.toggle("open", now);
        head.setAttribute("aria-expanded", now ? "true" : "false");
        head.querySelector(".caret").textContent = now ? "▲" : "▼";
        store.set("positions-open", now);
      }
    }, [
      el("span", { text: "Who wrote this, and when?" }),
      el("span", { class: "gap-tag " + p.gap, text: GAP_TEXT[p.gap] || p.gap }),
      el("span", { class: "caret", text: open ? "▲" : "▼" })
    ]);

    var grid = el("div", { class: "positions-body" });
    var card = dateCard(p);
    if (card) grid.appendChild(card);

    var views = el("div", { class: "stances" }, [
      el("div", { class: "stance" }, [
        el("h3", { text: "Traditional view" }),
        el("p", { class: "claim", text: p.trad }),
        el("p", { class: "why", text: p.tradWhy }),
        el("p", { class: "cite", text: p.tradSource })
      ]),
      el("div", { class: "stance" }, [
        el("h3", { text: "Critical view" }),
        el("p", { class: "claim", text: p.crit }),
        el("p", { class: "why", text: p.critWhy }),
        el("p", { class: "cite", text: p.critSource })
      ])
    ]);
    grid.appendChild(views);

    grid.appendChild(el("p", { class: "positions-foot", html:
      "<strong>Written for this volume, not quoted from a source.</strong> " +
      "The two summaries above are editorial: every claim is referenced so you " +
      "can check it, but the wording is ours, unlike the texts themselves, " +
      "which are reproduced verbatim. This volume is <em>arranged</em> by the " +
      "critical dating, which is a decision about order, not a verdict on " +
      "which column is right." }));

    // Wrapped in an h2 so the document runs h1 (work) > h2 (this panel) >
    // h3 (each view) > h2 (chapter). Screen-reader users navigate by
    // heading level, and a jump from h1 straight to h4 loses them.
    wrap.appendChild(el("h2", { class: "positions-h" }, [head]));
    wrap.appendChild(grid);
    return wrap;
  }

  /* ================================================================
     SAVING -- verses, not just chapters
     ================================================================ */

  var askedToPersist = false;

  function keepStorage() {
    if (askedToPersist) return;
    askedToPersist = true;
    try {
      if (navigator.storage && navigator.storage.persist) navigator.storage.persist();
    } catch (e) { /* older browsers, and private modes that refuse to answer */ }
  }

  /* Only what can be shown. A list holding a null or a number -- from an
     old build, a hand-edited file or a sync gone wrong -- used to take the
     whole Saved page down with it. The raw list is quarantined first, so
     dropping the unusable rows here loses nothing. */
  function savedItems() {
    var list = store.get("saved", []);
    if (!Array.isArray(list)) {
      if (lsGet("saved") !== null) quarantine("saved", lsGet("saved"));
      return [];
    }
    var good = list.filter(function (s) {
      return s && typeof s === "object" && typeof s.id === "string";
    });
    if (good.length !== list.length && lsGet("saved") !== null) quarantine("saved", lsGet("saved"));
    return good;
  }

  function isSaved(id) {
    return savedItems().some(function (s) { return s.id === id; });
  }

  /* The most a browser is asked to hold. It is a real limit -- localStorage
     is a few megabytes and a saved verse carries its text -- but it is the
     reader's limit, not a secret one, so passing it is said out loud. */
  var SAVED_CAP = 500;

  function toggleSave(item) {
    var list = savedItems().filter(function (s) { return s.id !== item.id; });
    var wasSaved = list.length !== savedItems().length;
    if (!wasSaved) {
      item.at = Date.now();
      list.unshift(item);
    }
    var dropped = Math.max(0, list.length - SAVED_CAP);
    var oldest = dropped ? list[SAVED_CAP] : null;
    if (!store.set("saved", list.slice(0, SAVED_CAP))) {
      announce(STORAGE_FAILED);
      return wasSaved;          // nothing changed, so neither does the button
    }
    if (!wasSaved) keepStorage();
    if (dropped) {
      announce("Saved. That is " + SAVED_CAP + ", the most this browser is " +
               "asked to hold, so the oldest was removed to make room" +
               (oldest && oldest.label ? " (" + oldest.label + ")" : "") +
               ". Keep a copy from the Saved page if you want them all.");
    } else {
      announce(wasSaved ? "Removed from saved" : "Saved");
    }
    return !wasSaved;
  }

  function verseId(ref) { return ref.work + "/" + ref.chapter + "/v" + ref.v; }


  var SOURCE_CITE = {
    web: "The World English Bible with Deuterocanon (eBible.org), public domain",
    charles: "R. H. Charles, ed., The Apocrypha and Pseudepigrapha of the Old " +
             "Testament, Oxford, 1913, public domain",
    anf: "Ante-Nicene Fathers, ed. Alexander Roberts and James Donaldson, " +
         "1885, public domain",
    editorial: "Editorial summary written for this volume; no public-domain " +
               "primary text was available"
  };

  /* The verse menu and the saved page both need to name a work's edition and
     era, and neither of them is inside the view that loaded the manifest.
     route() puts it here as it goes. */
  var MANIFEST = null;

  function workContext(manifest, workId) {
    manifest = manifest || MANIFEST;
    if (!manifest) return null;
    var found = null;
    manifest.sections.forEach(function (s) {
      s.works.forEach(function (w) {
        if (w.id === workId) found = { work: w, section: s };
      });
    });
    return found;
  }

  var SITE = "https://thebookandme.com/";

  function siteRoot() {
    if (location.protocol === "file:") return SITE;
    /* Everything up to the last slash: "/" on the custom domain, "/The-Book/"
       on the project Pages address that still redirects here, and whatever a
       local server is serving from while this is being worked on. */
    return location.origin + location.pathname.replace(/[^/]*$/, "");
  }

  function permalink(ref) {
    var ctx = workContext(null, ref.work);
    var slugs = ctx && ctx.work.slugs;
    var slug = slugs && slugs[ref.chapter];
    if (!slug) {
      return siteRoot() + "#/read/" + ref.work + "/" + ref.chapter +
             (ref.v ? "/v" + ref.v : "");
    }
    return siteRoot() + "read/" + ref.work + "/" + slug + "/" +
           (ref.v ? "#v" + ref.v : "");
  }

  /* A stable key, so two people citing the same verse produce the same one. */
  function bibKey(ctx, ref) {
    var stem = (ctx ? ctx.work.id : ref.work).replace(/[^a-z0-9]+/gi, "");
    return "thebook:" + stem + (ref.chapter + 1) + (ref.v ? "." + ref.v : "");
  }

  function citation(manifest, ref, style) {
    var ctx = workContext(manifest, ref.work);
    if (!ctx) return permalink(ref);
    var title = titleCase(ctx ? ctx.work.title : ref.work);
    var where = title + " " + ref.label + (ref.v ? ":" + ref.v : "");
    var edition = SOURCE_CITE[ctx && ctx.work.source] || "";
    var era = ctx ? (ctx.section.name || ctx.section.title) : "";
    var eraDates = ctx ? ctx.section.dates : "";
    var url = permalink(ref);
    var today = new Date().toISOString().slice(0, 10);

    if (style === "bibtex") {
      return "@incollection{" + bibKey(ctx, ref) + ",\n" +
        "  title     = {" + where + "},\n" +
        "  booktitle = {The Book in Order: Every Text in the Order It Was Written},\n" +
        "  edition   = {" + edition + "},\n" +
        (era ? "  series    = {" + titleCase(era) +
               (eraDates ? ", " + eraDates : "") + "},\n" : "") +
        "  url       = {" + url + "},\n" +
        "  urldate   = {" + today + "}\n" +
        "}";
    }

    /* Plain, for pasting into anything that is not a bibliography. */
    return where + ". " + edition + ". " +
           (era ? "Arranged under " + titleCase(era) +
                  (eraDates ? ", " + eraDates : "") + ". " : "") +
           url + " (accessed " + today + ").";
  }

  function copyText(text, button, said) {
    var done = function () {
      var was = button.textContent;
      button.textContent = "Copied";
      announce(said);
      setTimeout(function () { button.textContent = was; }, 1600);
    };
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(done, done);
    else done();
  }

  /* The same button feedback copyText() gives, for the things that are not a
     copy: a word in place of the label, put back after a moment. Saying it
     on the button as well as to the screen reader, because a file written to
     a downloads folder is otherwise a button that appears to do nothing. */
  function flash(button, word) {
    if (!button) return;
    var was = button.textContent;
    button.textContent = word;
    setTimeout(function () { button.textContent = was; }, 1600);
  }

  /* A file, rather than the clipboard. Everything the reader keeps lives in
     one browser's storage and can be cleared by it without warning, so this
     is the copy that survives that -- and the only way to carry saved verses
     to another browser, or between this site and the same site installed to
     a home screen, which do not share storage. */
  function saveFile(text, button, name, type) {
    var stamp = new Date().toISOString().slice(0, 10);
    var url;
    try {
      url = URL.createObjectURL(new Blob([text], { type: type || "application/json" }));
    } catch (e) {
      announce("This browser would not let the page write a file.");
      flash(button, "Could not write");
      return;
    }
    var a = el("a", { href: url, download: name || ("the-book-saved-" + stamp + ".json") });
    document.body.appendChild(a);
    a.click();
    a.remove();
    /* Revoked late: a browser that has not finished reading the blob when
       the URL goes gets an empty file. */
    setTimeout(function () { URL.revokeObjectURL(url); }, 30000);
    announce("Backup written.");
    flash(button, "Written");
  }

  function unwrapCharles(text) {
    /* Charles marks a word he supplied or doubted with two or more brackets.
       The words stay. A single pair is his restoration and stays too. */
    var prev;
    text = String(text || "");
    do {
      prev = text;
      text = text.replace(/\[{2,}([\s\S]*?)\]{2,}/g, "$1");
    } while (text !== prev);
    text = text.replace(/\[{2,}/g, "").replace(/\]{2,}/g, "");
    return text.replace(/\s+/g, " ").trim();
  }

  function shortBrief(ref) {
    var bits = [];
    (ref.opening || []).forEach(function (v) { if (v && v.t) bits.push(unwrapCharles(v.t)); });
    if (!bits.length) (ref.paras || []).forEach(function (p) { bits.push(unwrapCharles(p)); });
    if (!bits.length) bits.push(unwrapCharles(ref.t || ""));
    var quote = "";
    for (var i = 0; i < bits.length; i++) {
      if (!bits[i]) continue;
      if (quote && quote.split(/\s+/).length >= 70) break;
      quote = quote ? quote + " " + bits[i] : bits[i];
    }
    var words = quote.split(/\s+/);
    if (words.length > 90) quote = words.slice(0, 90).join(" ") + "…";
    var url = "https://thebookandme.com/read/" + ref.work + "/" +
              (ref.slug || ref.chapter) + "/";
    return [
      "Write a YouTube Short for The Book and Me.",
      "Follow every rule in https://thebookandme.com/shorts.json . Those rules win if anything else conflicts.",
      "",
      "Chapter: " + titleCase(ref.workTitle || "") + " " + (ref.label || ""),
      "The volume's note (a range, not a fact): " + (ref.note || "None given."),
      "URL: " + url,
      "",
      "Quotation (this is the script; do not paraphrase):",
      "“" + quote + "”"
    ].join("\n");
  }

  var menu = null;
  function closeMenu() {
    if (menu) {
      var owner = menu.owner;
      menu.node.remove();
      menu = null;
      if (owner) owner.setAttribute("aria-expanded", "false");
    }
  }

  function verseMenu(button, ref) {
    var open = menu && menu.owner === button;
    closeMenu();
    if (open) return;

    var id = verseId(ref);
    var node = el("div", { class: "vmenu", role: "menu",
                           "aria-label": "Actions for verse " + ref.v });

    var saveBtn = el("button", {
      role: "menuitem",
      text: isSaved(id) ? "★  Saved — tap to remove" : "☆  Save this verse",
      onclick: function (e) {
        var now = toggleSave({
          id: id, kind: "verse", work: ref.work, workTitle: ref.workTitle,
          chapter: ref.chapter, label: ref.label, v: ref.v, t: ref.t
        });
        e.currentTarget.textContent = now
          ? "★  Saved — tap to remove" : "☆  Save this verse";
        span.classList.toggle("is-saved", now);
      }
    });
    var span = button.parentNode;
    node.appendChild(saveBtn);

    /* Offered when there is any voice to read it with. It used to ask only
       about the device engine, so a phone with no speech engine but a working
       recording -- which is most of them, and the case the recording exists
       for -- was not offered the one thing that would have read it. */
    if ((SPEECH_OK || AUDIO_OK) && !nar.blocked) {
      node.appendChild(el("button", {
        role: "menuitem", text: "▶  Read aloud from here",
        onclick: function () { closeMenu(); listenFromVerse(ref.v); }
      }));
    }

    node.appendChild(el("button", {
      role: "menuitem", text: "🔗  Copy link to this verse",
      onclick: function (e) {
        copyText(permalink(ref), e.currentTarget, "Link copied");
      }
    }));

    /* A reference to this volume is worth having only if it says which
       public-domain edition the text is from and where the passage sits in
       the composition order. Both are in the manifest; neither is in the
       reference a reader would otherwise type. */
    node.appendChild(el("button", {
      role: "menuitem", text: "❝  Copy a citation",
      onclick: function (e) {
        copyText(citation(MANIFEST, ref, "plain"), e.currentTarget,
                 "Citation copied");
      }
    }));

    node.appendChild(el("button", {
      role: "menuitem", text: "📚  Copy as BibTeX",
      onclick: function (e) {
        copyText(citation(MANIFEST, ref, "bibtex"), e.currentTarget,
                 "BibTeX copied");
      }
    }));

    node.appendChild(el("button", {
      role: "menuitem", text: "⧉  Copy the verse text",
      onclick: function (e) {
        var text = ref.t + " — " + titleCase(ref.workTitle) + " " +
                   ref.label + ":" + ref.v;
        var done = function () {
          e.currentTarget.textContent = "⧉  Text copied";
          announce("Verse text copied");
        };
        if (navigator.clipboard) navigator.clipboard.writeText(text).then(done, done);
        else done();
      }
    }));

    /* The brief a model needs in order not to invent the verse. The rules
       live in shorts.json, which is the file an automation fetches; this
       only hands over the chapter the reader is standing in. */
    node.appendChild(el("button", {
      role: "menuitem", text: "🎬  Copy a short brief",
      onclick: function (e) {
        copyText(shortBrief(ref), e.currentTarget, "Short brief copied");
      }
    }));

    span.appendChild(node);
    button.setAttribute("aria-expanded", "true");
    menu = { node: node, owner: button };
    node.querySelector("button").focus();
  }

  /* ================================================================
     LEXICON -- click any word
     ================================================================ */

  var aliasTable = null;

  function wordAt(x, y) {
    /* Find the word under the pointer without wrapping every word in a span.
       Psalms alone would be ~800,000 elements; this touches none. */
    var range = null;
    if (document.caretRangeFromPoint) {
      range = document.caretRangeFromPoint(x, y);
    } else if (document.caretPositionFromPoint) {
      var pos = document.caretPositionFromPoint(x, y);
      if (pos) {
        range = document.createRange();
        range.setStart(pos.offsetNode, pos.offset);
        range.collapse(true);
      }
    }
    if (!range || range.startContainer.nodeType !== 3) return null;

    var text = range.startContainer.nodeValue || "";
    var i = range.startOffset;
    var isWord = function (c) { return /[A-Za-z’']/.test(c); };
    if (!isWord(text.charAt(i)) && !isWord(text.charAt(i - 1))) return null;

    var a = i, b = i;
    while (a > 0 && isWord(text.charAt(a - 1))) a--;
    while (b < text.length && isWord(text.charAt(b))) b++;
    if (b <= a) return null;

    return { text: text, start: a, end: b, word: text.slice(a, b) };
  }

  function phrasesAround(hit) {
    /* Longest match first, so "Sea of Galilee" beats "Sea". */
    var before = hit.text.slice(Math.max(0, hit.start - 40), hit.start);
    var after = hit.text.slice(hit.end, hit.end + 40);
    var lead = (before.match(/([A-Za-z'’]+\s+){0,2}$/) || [""])[0];
    var tail = (after.match(/^(\s+[A-Za-z'’]+){0,2}/) || [""])[0];
    var leadWords = lead.trim().split(/\s+/).filter(Boolean);
    var tailWords = tail.trim().split(/\s+/).filter(Boolean);

    var out = [];
    for (var l = leadWords.length; l >= 0; l--) {
      for (var t = tailWords.length; t >= 0; t--) {
        out.push(leadWords.slice(leadWords.length - l)
          .concat([hit.word], tailWords.slice(0, t)).join(" "));
      }
    }
    out.sort(function (a, b) { return b.length - a.length; });
    return out;
  }

  function lookup(term) {
    var key = normTerm(term);
    if (!key) return Promise.resolve(null);
    return getJSON("lexicon-aliases.json").catch(function () { return {}; })
      .then(function (al) {
        aliasTable = al;
        var target = al[key] || key;
        var shard = /^[a-z]/.test(target) ? target[0] : "0";
        return Promise.all([
          getJSON("lexicon/" + shard + ".json").catch(function () { return {}; }),
          getJSON("places/" + shard + ".json").catch(function () { return {}; })
        ]).then(function (r) {
          var table = r[0], places = r[1];
          var hit = table[target];
          // Singular/plural and possessive are the common misses.
          if (!hit && /s$/.test(target)) hit = table[target.replace(/s$/, "")];
          if (!hit) hit = table[target + "s"];
          var place = places[target] ||
                      (/s$/.test(target) ? places[target.replace(/s$/, "")] : null);
          if (!hit && !place) return englishLookup(target);
          return { key: target, entry: hit, place: place };
        });
      });
  }

  /* Grammar is not a word somebody is asking about. The same list the
     English dictionary was built with, so a click on "the" stays a miss
     rather than a definition of the definite article. */
  var ENGLISH_STOP = {
    a: 1, an: 1, and: 1, are: 1, as: 1, at: 1, be: 1, but: 1, by: 1, for: 1,
    from: 1, had: 1, has: 1, have: 1, he: 1, her: 1, him: 1, his: 1, i: 1,
    in: 1, is: 1, it: 1, me: 1, my: 1, no: 1, not: 1, of: 1, on: 1, or: 1,
    our: 1, out: 1, shall: 1, she: 1, so: 1, that: 1, the: 1, their: 1,
    them: 1, then: 1, there: 1, they: 1, this: 1, to: 1, unto: 1, up: 1,
    was: 1, we: 1, were: 1, which: 1, who: 1, will: 1, with: 1, you: 1,
    your: 1, all: 1, when: 1, if: 1, into: 1, upon: 1, one: 1, also: 1, now: 1
  };

  function englishKeys(key) {
    var out = [];
    function add(s) {
      if (s && s.length > 2 && !ENGLISH_STOP[s] && out.indexOf(s) < 0) out.push(s);
    }
    add(key);
    if (/ies$/.test(key)) add(key.replace(/ies$/, "y"));
    if (/es$/.test(key)) add(key.replace(/es$/, ""));
    if (/s$/.test(key) && !/ss$/.test(key)) add(key.replace(/s$/, ""));
    if (/ied$/.test(key)) add(key.replace(/ied$/, "y"));
    if (/ed$/.test(key)) {
      add(key.replace(/ed$/, "e"));
      add(key.replace(/ed$/, ""));
      if (/(.)\1ed$/.test(key)) add(key.replace(/(.)\1ed$/, "$1"));
    }
    if (/ing$/.test(key)) {
      add(key.replace(/ing$/, "e"));
      add(key.replace(/ing$/, ""));
      if (/(.)\1ing$/.test(key)) add(key.replace(/(.)\1ing$/, "$1"));
    }
    if (/ly$/.test(key)) add(key.replace(/ly$/, ""));
    return out;
  }

  function englishLookup(key) {
    var keys = englishKeys(key);
    if (!keys.length) return Promise.resolve(null);
    var shard = /^[a-z]/.test(keys[0]) ? keys[0][0] : "0";
    return getJSON("english/" + shard + ".json").catch(function () { return {}; })
      .then(function (table) {
        for (var i = 0; i < keys.length; i++) {
          var hit = table[keys[i]];
          if (hit && hit.text) {
            return { key: keys[i], entry: hit, place: null, dict: "english" };
          }
        }
        return null;
      });
  }

  var sheet = null;

  function closeSheet() {
    if (!sheet) return;
    sheet.remove();
    sheet = null;
    // Send focus back where it came from, or a keyboard user is dumped at
    // the top of the document every time they close a definition.
    if (lastFocus && document.contains(lastFocus)) lastFocus.focus();
    lastFocus = null;
  }

  function lookupAndShow(term) {
    if (!term) return;
    lookup(term).then(function (found) { showEntry(term, found); });
  }

  /* How far back to stand, by what kind of thing it is. A region needs the
     camera much higher than a village, and pretending otherwise would show a
     confident pin on a territory. */

  /* The frame the biblical material sits in: 1,209 of the 1,232 places. The
     23 outside it are Rome, Tarshish, Spain, Ophir and the rest of the
     western and eastern horizon, and they are why the world layer exists. */
  var LEVANT = { w: 20, s: 12, e: 55, n: 42 };

  /* Asked each time rather than once: a laptop with a touchscreen answers
     differently depending on what the reader last used, and the answer only
     ever costs a media query. */
  function coarsePointer() {
    return !!(window.matchMedia &&
              window.matchMedia("(pointer: coarse)").matches);
  }

  var liveMaps = [];

  function watchMap(wrap, redraw) {
    liveMaps.push({ wrap: wrap, redraw: redraw });
  }

  function redrawLiveMaps() {
    liveMaps = liveMaps.filter(function (m) { return m.wrap.isConnected; });
    liveMaps.forEach(function (m) { if (m.wrap.open) m.redraw(); });
  }

  document.getElementById("theme").addEventListener("click", function () {
    // After the class has actually changed, not while it is being changed.
    setTimeout(redrawLiveMaps, 0);
  });
  if (window.matchMedia) {
    var schemeQuery = window.matchMedia("(prefers-color-scheme: dark)");
    if (schemeQuery.addEventListener) {
      schemeQuery.addEventListener("change", redrawLiveMaps);
    }
  }
  window.addEventListener("resize", redrawLiveMaps);

  function inFrame(p, f) {
    return p.lon >= f.w && p.lon <= f.e && p.lat >= f.s && p.lat <= f.n;
  }

  /* Equirectangular, with longitude stretched by the cosine of the middle
     latitude so the Mediterranean is not squashed into an oval. Enough for a
     frame this size, and it is four lines rather than a projection library. */
  function projector(frame, w, h) {
    var midlat = (frame.n + frame.s) / 2 * Math.PI / 180;
    var kx = Math.cos(midlat);
    var spanX = (frame.e - frame.w) * kx;
    var spanY = frame.n - frame.s;
    var scale = Math.min(w / spanX, h / spanY);
    var offX = (w - spanX * scale) / 2;
    var offY = (h - spanY * scale) / 2;
    return {
      x: function (lon) { return offX + (lon - frame.w) * kx * scale; },
      y: function (lat) { return offY + (frame.n - lat) * scale; },
      scale: scale
    };
  }

  /* Canvas colours cannot be CSS variables, so they are read from the page
     at draw time. Reading them each draw rather than once is what makes the
     map follow the theme instead of being the one element that ignores it. */
  function inkOf(el) {
    var cs = getComputedStyle(document.documentElement);
    var pick = function (n, fallback) {
      return (cs.getPropertyValue(n) || "").trim() || fallback;
    };
    return {
      sea: pick("--paper", "#f2eee5"),
      land: pick("--paper-2", "#e8e2d6"),
      /* The fill between land and sea is a few points of lightness in either
         theme, and in the dark one it is almost nothing. The coastline is
         what actually makes the shape readable, so it is drawn in the text
         colour rather than the rule colour, which is near-invisible on a
         dark ground. */
      coast: pick("--ink-faint", "#857c8a"),
      pin: pick("--accent", "#6b2d5b"),
      faint: pick("--ink-faint", "#857c8a"),
      /* Names are drawn on top of land, sea and pins, so they carry a halo
         of the ground behind them rather than relying on contrast with
         whatever they happen to land on. */
      text: pick("--ink", "#1d1822"),
      halo: pick("--paper", "#eee7d9")
    };
  }

  var VIEW = {
    point: 4000, within: 3000, approximate: 25000, region: 400000
  };

  var KIND_LABEL = {
    point: "Identified location",
    within: "Inside a larger city",
    approximate: "Approximate location",
    region: "A region, not a point"
  };

  /* One canvas, drawn from a frame, a set of rings and a set of places.
     Returns a redraw function; everything that changes -- theme, zoom, the
     frame -- goes through it, so there is one drawing path and not three. */
  function drawMap(canvas, state) {
    var ctx = canvas.getContext("2d");
    var box = canvas.getBoundingClientRect();
    var w = Math.max(1, Math.round(box.width));
    var h = Math.max(1, Math.round(box.height));

    /* Without this the map is blurry on every phone made since 2014. */
    var dpr = window.devicePixelRatio || 1;
    if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
      canvas.width = w * dpr;
      canvas.height = h * dpr;
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    var ink = inkOf(canvas);
    var f = state.view;
    var pr = projector(f, w, h);

    ctx.fillStyle = ink.sea;
    ctx.fillRect(0, 0, w, h);

    /* Every ring in one path, filled even-odd, so a lake enclosed by land is
       drawn as water rather than as ground. */
    ctx.beginPath();
    state.rings.forEach(function (ring) {
      for (var i = 0; i < ring.length; i += 2) {
        var x = pr.x(ring[i]), y = pr.y(ring[i + 1]);
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.closePath();
    });
    ctx.fillStyle = ink.land;
    ctx.fill("evenodd");
    ctx.strokeStyle = ink.coast;
    ctx.lineWidth = 1;
    ctx.globalAlpha = 0.55;
    ctx.stroke();
    ctx.globalAlpha = 1;

    /* Neither overlay below removes a place from the canvas. Dimming and
       ringing are the whole vocabulary, deliberately: the page promises that
       the list beside the map holds the same places the map draws, and an
       overlay that filtered pins would quietly break that promise while
       still looking like a working map. */
    var kin = state.kin ? state.kin.counts : null;

    /* Jerusalem is named 719 times and Jabbok seven. Linear sizing makes one
       a blot and the other invisible, so the count is taken as a logarithm:
       the difference stays legible without the big ones swallowing the map. */
    state.hit = [];
    state.places.forEach(function (p) {
      var x = pr.x(p.lon), y = pr.y(p.lat);
      if (x < -20 || y < -20 || x > w + 20 || y > h + 20) return;
      var r = 2.2 + Math.log(1 + (p.mentions || 1)) * 1.15;
      state.hit.push({ x: x, y: y, r: Math.max(r, coarsePointer() ? 22 : 9),
                       place: p });

      /* With a place chosen, the ones it shares a chapter with keep their
         weight and the rest fall back. Nothing is drawn between them: a line
         from one pin to another says the text moved from here to there, and
         being named in the same chapter does not say that. */
      var weight = !kin || p === state.chosen || kin[p.key] > 0 ? 1 : 0.25;

      ctx.beginPath();
      if (p.kind === "region") {
        /* A region is not a pin. It gets a soft halo centred on the point
           the source gives, which is a point inside it, not its middle. */
        var g = ctx.createRadialGradient(x, y, 0, x, y, r * 3.2);
        g.addColorStop(0, ink.pin);
        g.addColorStop(1, "transparent");
        /* The halo is already translucent, so emphasis multiplies rather
           than replaces -- setting it flat would make a dimmed region the
           most solid thing on the map. */
        ctx.globalAlpha = 0.28 * weight;
        ctx.fillStyle = g;
        ctx.arc(x, y, r * 3.2, 0, 6.284);
        ctx.fill();
        ctx.globalAlpha = 1;
      } else if (p.kind === "approximate") {
        /* Open, because the ring says "somewhere here" and a filled dot
           would say "here". */
        ctx.globalAlpha = weight;
        ctx.arc(x, y, r, 0, 6.284);
        ctx.strokeStyle = ink.pin;
        ctx.lineWidth = 1.5;
        ctx.setLineDash([2, 2]);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.globalAlpha = 1;
      } else {
        ctx.globalAlpha = weight;
        ctx.arc(x, y, r, 0, 6.284);
        ctx.fillStyle = ink.pin;
        ctx.fill();
        ctx.strokeStyle = ink.sea;
        ctx.lineWidth = 1;
        ctx.stroke();
        ctx.globalAlpha = 1;
      }

      /* A place the library has not named before this chapter. The mark is a
         finely dashed ring outside the pin: clear of the chosen ring, which
         is solid and closer in, and clear of an approximate pin's own dashes,
         which sit on the pin itself rather than around it. */
      if (state.firstHere && state.firstHere[p.key]) {
        ctx.beginPath();
        ctx.arc(x, y, r + 5.5, 0, 6.284);
        ctx.strokeStyle = ink.pin;
        ctx.lineWidth = 1;
        ctx.globalAlpha = 0.6 * weight;
        ctx.setLineDash([1, 3]);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.globalAlpha = 1;
      }

      if (p === state.chosen) {
        ctx.beginPath();
        ctx.arc(x, y, r + 4, 0, 6.284);
        ctx.strokeStyle = ink.pin;
        ctx.lineWidth = 2;
        ctx.stroke();
      }
    });

    var labels = state.places.slice().sort(function (a, b) {
      if (a === state.chosen) return -1;
      if (b === state.chosen) return 1;
      return (b.mentions || 0) - (a.mentions || 0);
    });
    var taken = [];
    ctx.font = "500 11px " + (getComputedStyle(canvas).fontFamily || "sans-serif");
    ctx.textBaseline = "middle";
    labels.forEach(function (p) {
      var hit = null;
      state.hit.forEach(function (h) { if (h.place === p) hit = h; });
      if (!hit) return;                       // off the canvas at this zoom

      // Dimmed places are context rather than subject: naming them all
      // would undo the emphasis the choosing just made.
      var kin = state.kin && state.kin.counts;
      if (kin && p !== state.chosen && !(kin[p.key] > 0)) return;

      var pad = 3;
      var wide = ctx.measureText(p.name).width;
      var bx = hit.x + hit.r * 0.5 + 5, by = hit.y;
      var box = { l: bx - pad, r: bx + wide + pad, t: by - 7, b: by + 7 };
      // Flip to the left rather than run off the edge.
      if (box.r > canvas.clientWidth - 2) {
        bx = hit.x - hit.r * 0.5 - 5 - wide;
        box = { l: bx - pad, r: bx + wide + pad, t: by - 7, b: by + 7 };
      }
      if (box.l < 2 || box.t < 2 || box.b > canvas.clientHeight - 2) return;
      var clash = taken.some(function (t) {
        return !(box.r < t.l || box.l > t.r || box.b < t.t || box.t > t.b);
      });
      if (clash) return;
      taken.push(box);

      ctx.globalAlpha = p === state.chosen ? 1 : 0.88;
      ctx.lineJoin = "round";
      ctx.lineWidth = 3;
      ctx.strokeStyle = ink.halo;
      ctx.strokeText(p.name, bx, by);
      ctx.fillStyle = p === state.chosen ? ink.pin : ink.text;
      ctx.fillText(p.name, bx, by);
      ctx.globalAlpha = 1;
    });

    canvas.dataset.drawn = state.hit.map(function (h) {
      return h.place.name;
    }).join("\n");
  }


  /* Composition order costs one more file -- chapters.json, which the index
     and the search already fetch, so it is usually in the cache and always
     in the offline build. It is fetched when a reader first asks for first
     appearances rather than on every map, because a chapter map that nobody
     interrogates should not pay for it. */
  var libraryPromise = null;
  function libraryOrder() {
    if (!libraryPromise) {
      libraryPromise = Promise.all([
        getJSON("chapters.json"), getJSON("mentions.json")
      ]).then(function (both) {
        var chapters = both[0].chapters, mentions = both[1];
        var pos = {}, firstSeen = {};
        chapters.forEach(function (c, n) {
          var k = c[0] + "/" + c[1];
          pos[k] = n;
          (mentions[k] || []).forEach(function (key) {
            if (!(key in firstSeen)) firstSeen[key] = n;
          });
        });
        return { chapters: chapters, pos: pos, firstSeen: firstSeen };
      });
    }
    return libraryPromise;
  }

  /* Which places share a chapter with this one, and in how many chapters.
     Answered for one place at a time: the full table would be 1,232 squared
     to answer a question the reader asked about one pin. */
  var kinCache = {};
  function kinOf(key, mentions) {
    if (kinCache[key]) return kinCache[key];
    var counts = {}, chapters = 0;
    Object.keys(mentions).forEach(function (k) {
      var list = mentions[k];
      if (list.indexOf(key) < 0) return;
      chapters++;
      list.forEach(function (other) {
        if (other !== key) counts[other] = (counts[other] || 0) + 1;
      });
    });
    kinCache[key] = { counts: counts, chapters: chapters };
    return kinCache[key];
  }

  function chapterMap(workId, chapterIdx, chapterLabel) {
    var wrap = el("details", { class: "chapter-map" });
    var summary = el("summary", {}, [
      el("span", { text: "Where this chapter happens" })
    ]);
    var tally = el("span", { class: "map-tally" });
    summary.appendChild(tally);
    wrap.appendChild(summary);

    getJSON("mentions.json").then(function (table) {
      if (!tally.isConnected) return;
      var n = (table[workId + "/" + chapterIdx] || []).length;
      tally.textContent = n
        ? n + (n === 1 ? " place" : " places")
        : "none in the gazetteer";
      if (!n) tally.className = "map-tally none";
    }).catch(function () { /* the panel still opens and says so itself */ });

    var body = el("div", { class: "map-body" });
    wrap.appendChild(body);

    var loaded = false;
    wrap.addEventListener("toggle", function () {
      if (!wrap.open || loaded) return;
      loaded = true;
      body.appendChild(el("p", { class: "loading", text: "Loading the map…" }));

      getJSON("mentions.json").then(function (table) {
        var keys = table[workId + "/" + chapterIdx] || [];
        if (!keys.length) {
          body.innerHTML = "";
          body.appendChild(el("p", { class: "empty", text:
            "No place in the gazetteer is recorded as named in this chapter. " +
            "The gazetteer covers the books of the Hebrew Bible and the New " +
            "Testament; a chapter outside them, or one that names no place, " +
            "has nothing to draw." }));
          return;
        }

        var shards = {};
        keys.forEach(function (k) {
          shards[/^[a-z]/.test(k) ? k[0] : "0"] = true;
        });
        var names = Object.keys(shards);
        return Promise.all(names.map(function (s) {
          return getJSON("places/" + s + ".json").catch(function () { return {}; });
        })).then(function (loadedShards) {
          var all = {};
          loadedShards.forEach(function (t) {
            Object.keys(t).forEach(function (k) { all[k] = t[k]; });
          });
          /* A place record carries no key of its own -- it is the key that
             found it. Both overlays ask questions of the mention index,
             which is keyed, so the key has to come along. */
          var places = keys.map(function (k) {
            var p = all[k];
            if (p) p.key = k;
            return p;
          }).filter(Boolean);
          if (!places.length) {
            body.innerHTML = "";
            body.appendChild(el("p", { class: "empty",
              text: "The places named here have no coordinates on record." }));
            return;
          }

          /* World or Levant is not a preference, it is whether the chapter
             fits. Acts 27 sails to Rome; opening it on the Levant frame
             would show a reader an empty sea. */
          var needsWorld = places.some(function (p) {
            return !inFrame(p, LEVANT);
          });
          var frame = needsWorld
            ? { w: -25, s: -40, e: 100, n: 62 }
            : LEVANT;

          return getJSON("basemap/" + (needsWorld ? "world" : "levant") + ".json")
            .then(function (base) {
              body.innerHTML = "";
              build(body, places, base.rings, frame, needsWorld, table);
            });
        });
      }).catch(function (e) {
        body.innerHTML = "";
        body.appendChild(el("p", { class: "empty",
          text: "The map could not be loaded. " + String(e.message) }));
      });
    });

    function build(root, places, rings, frame, isWorld, table) {
      var state = {
        rings: rings, places: places, home: frame, view: frame,
        chosen: null, hit: [], kin: null, firstHere: null
      };
      var here = workId + "/" + chapterIdx;
      var onCanvas = {};
      places.forEach(function (p) { onCanvas[p.key] = p; });

      var canvas = el("canvas", {
        class: "map-canvas",
        /* The canvas itself is decoration; the list below it is the content,
           and pointing at it by id is what keeps that claim honest. */
        role: "img",
        "aria-describedby": "map-list-" + workId + "-" + chapterIdx
      });
      var stage = el("div", { class: "map-stage" }, [canvas]);

      /* Give the box the frame's own proportions. Left to fill whatever width
         it is given, a frame taller than it is wide sits in the middle of a
         letterbox with empty margins either side -- and the Levant layer is
         clipped to the frame, so those margins really are empty rather than
         showing the next country along. */
      var midlat = (frame.n + frame.s) / 2 * Math.PI / 180;
      var aspect = ((frame.e - frame.w) * Math.cos(midlat)) / (frame.n - frame.s);
      stage.style.setProperty("--map-aspect", aspect.toFixed(3));
      root.appendChild(stage);

      var redraw = function () { drawMap(canvas, state); };

      var detail = el("div", { class: "map-detail", hidden: true });

      /* Which places share a chapter with this one. The count is of
         chapters, and it is kept well away from placeBlock's "named in N
         passages", which counts something else entirely: Jerusalem is 293
         chapters and 719 passages, and one number wearing the other's
         sentence would be worse than no number at all. */
      function kinBlock(p) {
        var kin = kinOf(p.key, table);
        var ranked = Object.keys(kin.counts).sort(function (a, b) {
          return kin.counts[b] - kin.counts[a] ||
                 (onCanvas[a] ? -1 : 1) - (onCanvas[b] ? -1 : 1) ||
                 a.localeCompare(b);
        }).slice(0, 8);

        var box = el("div", { class: "map-kin" });
        box.appendChild(el("h4", { text: "Named in the same chapter as" }));

        if (!ranked.length) {
          box.appendChild(el("p", { class: "map-kin-none", text:
            "Nowhere. Every chapter that names " + p.name + " names no "
            + "other place in the gazetteer." }));
          return box;
        }

        var ol = el("ol", { class: "map-kin-list" });
        ranked.forEach(function (key) {
          var mate = onCanvas[key];
          var count = kin.counts[key];
          var tail = " · " + count + (count === 1 ? " chapter" : " chapters");
          var li = el("li", {});
          if (mate) {
            /* On this map already, so it can be pointed at. */
            var b = el("button", { class: "map-kin-here", text: mate.name,
                                   onclick: function () { choose(mate); } });
            b.appendChild(el("span", { class: "map-kin-count", text: tail }));
            li.appendChild(b);
          } else {
            /* Off this canvas, so its shard was never loaded and all we hold
               is the index key. "bethel 1" is a lookup key, not a name; the
               gazetteer's own "Bethel 1" is, so it is worth the fetch. The
               shards are small and cached, and the eight shown here are the
               most it can ever ask for. */
            var span = el("span", { class: "map-kin-name", text: key });
            li.appendChild(span);
            li.appendChild(el("span", { class: "map-kin-count", text: tail }));
            getJSON("places/" + (/^[a-z]/.test(key) ? key[0] : "0") + ".json")
              .then(function (shard) {
                if (shard[key]) span.textContent = shard[key].name;
              }).catch(function () { /* the key is a readable fallback */ });
          }
          ol.appendChild(li);
        });
        box.appendChild(ol);

        box.appendChild(el("p", { class: "map-kin-note", text:
          "Counted over every chapter in the volume, from the same curated "
          + "references the pins come from. Sharing a chapter is not travel "
          + "between two places and not a route: nothing here records the "
          + "order a chapter names things in, so nothing here draws one." }));
        return box;
      }

      /* Where the library first names this place, in the order the volume is
         arranged in. Needs chapters.json, so it arrives after the panel. */
      function arrivalLine(p) {
        var line = el("p", { class: "map-arrival" });
        libraryOrder().then(function (order) {
          if (state.chosen !== p) return;   // the reader has moved on
          var first = order.firstSeen[p.key];
          if (first === undefined) return;
          if (first === order.pos[here]) {
            line.appendChild(el("strong", { text: "First named here." }));
            line.appendChild(document.createTextNode(
              " Nothing earlier in the arrangement names " + p.name + "."));
          } else {
            var c = order.chapters[first];
            line.appendChild(document.createTextNode("First named in "));
            line.appendChild(el("a", {
              href: "#/read/" + c[0] + "/" + c[1],
              text: c[3] + ", " + c[2]
            }));
            line.appendChild(document.createTextNode("."));
          }
          line.appendChild(el("span", { class: "map-arrival-note", text:
            " That is where the text sits in this volume's composition "
            + "order, which is an argument about when things were written. "
            + "It is not when the place came to exist, and not the first "
            + "time anyone wrote it down." }));
        });
        return line;
      }

      function choose(p) {
        state.chosen = p;
        state.kin = kinOf(p.key, table);
        detail.innerHTML = "";
        detail.hidden = false;
        detail.appendChild(el("h3", { class: "map-detail-name", text: p.name }));
        detail.appendChild(placeBlock(p));
        detail.appendChild(arrivalLine(p));
        detail.appendChild(kinBlock(p));
        redraw();
        var mates = Object.keys(state.kin.counts).filter(function (k) {
          return onCanvas[k];
        }).length;
        announce(p.name + ", " + (KIND_LABEL[p.kind] || "location") + ". " +
                 (mates ? mates + (mates === 1 ? " place" : " places") +
                          " on this map " +
                          (mates === 1 ? "is" : "are") +
                          " named in a chapter with it."
                        : "No other place on this map is named in a chapter " +
                          "with it.") +
                 " The full list is in the panel.");
      }

      /* A gesture that panned or pinched is not also a choice. Set by the
         pointer handlers below and read here; it used to be set and read by
         nothing at all. */
      var gestured = false;

      canvas.addEventListener("click", function (ev) {
        if (gestured) { gestured = false; return; }
        var b = canvas.getBoundingClientRect();
        var x = ev.clientX - b.left, y = ev.clientY - b.top;
        var best = null, bestD = Infinity;
        state.hit.forEach(function (h) {
          var d = Math.pow(h.x - x, 2) + Math.pow(h.y - y, 2);
          if (d < h.r * h.r && d < bestD) { best = h.place; bestD = d; }
        });
        if (best) choose(best);
      });

      /* Wheel zoom and drag pan, clamped so the frame cannot be dragged off
         into empty ocean and lost. */
      function clamp(v) {
        var home = state.home;
        var wSpan = Math.min(v.e - v.w, home.e - home.w);
        var hSpan = Math.min(v.n - v.s, home.n - home.s);
        if (v.w < home.w) { v.w = home.w; v.e = home.w + wSpan; }
        if (v.e > home.e) { v.e = home.e; v.w = home.e - wSpan; }
        if (v.s < home.s) { v.s = home.s; v.n = home.s + hSpan; }
        if (v.n > home.n) { v.n = home.n; v.s = home.n - hSpan; }
        return v;
      }

      function zoomBy(factor, fx, fy) {
        var v = state.view;
        var cw = (v.e - v.w), ch = (v.n - v.s);
        var nw = cw * factor, nh = ch * factor;
        var maxW = state.home.e - state.home.w;
        if (nw > maxW) { nw = maxW; nh = (state.home.n - state.home.s); }
        if (nw < maxW / 25) return;
        var ax = v.w + cw * fx, ay = v.n - ch * fy;
        state.view = clamp({
          w: ax - nw * fx, e: ax + nw * (1 - fx),
          n: ay + nh * fy, s: ay - nh * (1 - fy)
        });
        redraw();
      }

      canvas.addEventListener("wheel", function (ev) {
        ev.preventDefault();
        var b = canvas.getBoundingClientRect();
        zoomBy(ev.deltaY > 0 ? 1.18 : 0.85,
               (ev.clientX - b.left) / b.width,
               (ev.clientY - b.top) / b.height);
      }, { passive: false });

      var DEAD = 5;
      var pointers = {};
      var live = function () { return Object.keys(pointers); };
      var dragging = null;
      var pinching = null;

      function spread() {
        var ids = live();
        if (ids.length < 2) return null;
        var a = pointers[ids[0]], b2 = pointers[ids[1]];
        return {
          d: Math.hypot(a.x - b2.x, a.y - b2.y),
          mx: (a.x + b2.x) / 2, my: (a.y + b2.y) / 2
        };
      }

      canvas.addEventListener("pointerdown", function (ev) {
        pointers[ev.pointerId] = { x: ev.clientX, y: ev.clientY };
        canvas.setPointerCapture(ev.pointerId);
        if (live().length === 2) {
          pinching = spread();
          dragging = null;
          gestured = true;
        } else if (live().length === 1) {
          dragging = { x: ev.clientX, y: ev.clientY,
                       fromX: ev.clientX, fromY: ev.clientY, panning: false };
        }
      });

      canvas.addEventListener("pointermove", function (ev) {
        if (!pointers[ev.pointerId]) return;
        pointers[ev.pointerId] = { x: ev.clientX, y: ev.clientY };
        var b = canvas.getBoundingClientRect();

        if (pinching) {
          var now = spread();
          if (!now || !now.d || !pinching.d) return;
          zoomBy(pinching.d / now.d,
                 (now.mx - b.left) / b.width, (now.my - b.top) / b.height);
          pinching = now;
          return;
        }
        if (!dragging) return;

        // Nothing moves until the finger has meant it.
        if (!dragging.panning) {
          if (Math.abs(ev.clientX - dragging.fromX) < DEAD &&
              Math.abs(ev.clientY - dragging.fromY) < DEAD) return;
          dragging.panning = true;
          gestured = true;
        }
        var v = state.view;
        var dx = (ev.clientX - dragging.x) / b.width * (v.e - v.w);
        var dy = (ev.clientY - dragging.y) / b.height * (v.n - v.s);
        state.view = clamp({ w: v.w - dx, e: v.e - dx, n: v.n + dy, s: v.s + dy });
        dragging.x = ev.clientX; dragging.y = ev.clientY;
        redraw();
      });

      var endDrag = function (ev) {
        if (ev && ev.pointerId !== undefined) delete pointers[ev.pointerId];
        if (live().length < 2) pinching = null;
        if (!live().length) dragging = null;
      };
      canvas.addEventListener("pointerup", endDrag);
      canvas.addEventListener("pointercancel", endDrag);

      /* Off by default. The caption is a legend of three marks already, and
         a fourth drawn for every reader whether or not they asked is a
         busier map for no gain -- and this one needs a sentence of
         qualification that only makes sense once it has been asked for. */
      var firstOn = false;
      var firstChip = el("button", {
        class: "chip", "aria-pressed": "false", text: "First appearances",
        onclick: function () {
          firstChip.disabled = true;
          libraryOrder().then(function (order) {
            firstOn = !firstOn;
            state.firstHere = null;
            var n = 0;
            if (firstOn) {
              state.firstHere = {};
              places.forEach(function (p) {
                if (order.firstSeen[p.key] === order.pos[here]) {
                  state.firstHere[p.key] = true;
                  n++;
                }
              });
            }
            firstChip.setAttribute("aria-pressed", firstOn ? "true" : "false");
            firstChip.disabled = false;
            /* undefined, not zero: off means the caption loses the sentence
               altogether, where zero would have it announce a count of none. */
            paintFirst(firstOn ? n : undefined);
            redraw();
            announce(firstOn
              ? n + " of " + places.length + " places here are named for the "
                + "first time in the volume's composition order"
              : "First appearances hidden");
          }).catch(function () {
            firstChip.disabled = false;
            announce("The composition order could not be loaded");
          });
        }
      });

      /* Zoom without a wheel and without two hands.

         The wheel was the only way to change the scale, which means a phone
         had no way at all and a keyboard had none either. These are the same
         zoomBy the wheel and the pinch call, centred on the middle of the
         canvas rather than on a pointer, because a button has no position on
         the map. */
      function zoomChip(label, factor, said) {
        return el("button", {
          class: "chip", text: label, "aria-label": said,
          onclick: function () {
            zoomBy(factor, 0.5, 0.5);
            announce(said);
          }
        });
      }

      var tools = el("div", { class: "map-tools" }, [
        zoomChip("−", 1.35, "Zoom out"),
        zoomChip("+", 0.74, "Zoom in"),
        el("button", { class: "chip", text: "Reset", onclick: function () {
          /* The view and the chosen place, not the layer: the reader turned
             that on deliberately and did not ask for it to go away. */
          state.view = state.home; state.chosen = null; state.kin = null;
          detail.hidden = true; redraw();
          announce("Map reset");
        } }),
        firstChip
      ]);
      root.appendChild(tools);
      root.appendChild(detail);

      /* The list is the accessible copy of the canvas, and the only thing a
         keyboard can use. It carries the same places in the same order. */
      var list = el("ul", {
        class: "map-list",
        id: "map-list-" + workId + "-" + chapterIdx
      });
      places.slice().sort(function (a, b) {
        return (b.mentions || 0) - (a.mentions || 0);
      }).forEach(function (p) {
        var b = el("button", {
          class: "map-place map-" + p.kind,
          text: p.name,
          "data-place": p.key,
          onclick: function () { choose(p); }
        });
        /* Appended, never prepended: the button's first child is the name,
           and both the reader's eye and the checks that read this list start
           there. */
        b.appendChild(el("span", { class: "map-place-kind",
                                   text: KIND_LABEL[p.kind] || "Location" }));
        list.appendChild(el("li", {}, [b]));
      });

      /* The canvas is decoration; the list is the content. A mark that
         appeared on the canvas alone would be a layer a keyboard cannot
         reach, so the same fact is written here in words. */
      function paintFirst(n) {
        [].forEach.call(list.querySelectorAll(".map-place"), function (b) {
          var mark = b.querySelector(".map-place-first");
          var isFirst = state.firstHere && state.firstHere[b.dataset.place];
          b.classList.toggle("map-first", !!isFirst);
          if (isFirst && !mark) {
            b.appendChild(el("span", { class: "map-place-first",
              text: "First named here in the composition order" }));
          } else if (!isFirst && mark) {
            b.removeChild(mark);
          }
        });
        caption.innerHTML = captionHTML(n);
        canvas.setAttribute("aria-label", labelText(n));
      }

      function captionHTML(n) {
        return "<strong>" + fmt(places.length) + "</strong> " +
        (places.length === 1 ? "place is" : "places are") + " recorded as " +
        "named in " + esc(chapterLabel || "this chapter") + ". " +
        (isWorld ? "Shown on the world, because this chapter names somewhere " +
                   "outside the biblical frame. " : "") +
        "A filled dot is an identified location, a dashed ring an approximate " +
        "one, and a soft halo a region rather than a point — centred on a " +
        "spot inside it, not on its middle. " +
        /* Only while the layer is on. The qualification is the point: a
           dotted ring with no sentence attached would read as a claim about
           history, which is precisely what it is not. */
        (n === undefined ? "" :
          "A finely dotted outer ring marks the <strong>" + fmt(n) +
          "</strong> named here for the first time in the volume's " +
          "composition order — where the text sits in the argument about " +
          "when things were written, not when a place came to exist. " +
          "The gazetteer covers the Hebrew Bible and the New Testament and " +
          "only references somebody checked, so an absence here is a gap in " +
          "it rather than a fact about the text. ") +
        "Land outlines from Natural Earth, " +
        "public domain. No borders are drawn: there are none to draw.";
      }

      function labelText(n) {
        return "Map of " + places.length + " places named in this chapter. " +
          "The same places are listed below as links." +
          (n === undefined ? "" :
            " " + n + " of them are named here for the first time in the " +
            "volume's composition order.");
      }

      var caption = el("p", { class: "map-caption", html: captionHTML() });
      root.appendChild(caption);
      root.appendChild(list);

      canvas.setAttribute("aria-label", labelText());

      redraw();

      /* The theme is a button and a system setting, and the canvas has to
         follow both or it is the one element stuck in the old palette. The
         three listeners that watch for it are registered once for the whole
         page rather than once per map -- see watchMap below. */
      watchMap(wrap, redraw);
    }

    return wrap;
  }

  var UA = (typeof navigator !== "undefined" && navigator.userAgent) || "";
  var IS_ANDROID = /Android/.test(UA);
  var IS_MOBILE = IS_ANDROID || /iPhone|iPad|iPod|Mobi/.test(UA);
  var warmed = false;

  /* One <link rel=preconnect> to Google, added the first time a desktop
     reader reaches for the Maps chip, and never before: nothing is sent to
     Google until then. */
  function warmGoogle() {
    if (warmed) return;
    warmed = true;
    var l = document.createElement("link");
    l.rel = "preconnect";
    l.href = "https://www.google.com";
    document.head.appendChild(l);
  }

  function mapsChip(href, newTab) {
    var a = el("a", { class: "chip primary", href: href,
                      target: newTab ? "_blank" : null,
                      rel: "noopener noreferrer",
                      text: "📍  Open in Google Maps" });
    if (!IS_MOBILE) {
      ["pointerdown", "focus", "mouseenter"].forEach(function (ev) {
        a.addEventListener(ev, warmGoogle, { once: true });
      });
    }
    return a;
  }

  function placeBlock(p) {
    var dist = VIEW[p.kind] || 8000;
    // Google Earth's web URL. On a phone with the app installed this opens
    // it directly; otherwise it opens Earth in the browser.
    var earth = "https://earth.google.com/web/@" + p.lat + "," + p.lon +
                ",0a," + dist + "d,35y,0h,45t,0r";
    var maps = "https://www.google.com/maps/search/?api=1&query=" +
               p.lat + "," + p.lon;
    /* How the Google Maps chip leaves the page depends on the device, and
       only on the device (the user agent, not the window width: a narrow
       desktop window is still a desktop).
         Android: a geo: URI. The system hands it straight to the Maps app,
           with no browser tab opened first. The OpenStreetMap and Earth
           chips stay web links, so there is still a way out if no app
           answers.
         Other phones and tablets: the same https URL, in the same tab and
           without target=_blank. The universal link is intercepted by the
           app before any page loads; a new tab is what showed up blank
           while the hand-off happened.
         Desktop: unchanged, a new tab, plus a one-time preconnect to Google
           when the chip is first approached, so the connection is warm by
           the time it is clicked. */
    var mapsNew = true;
    if (IS_ANDROID) {
      var label = p.name ? "(" + encodeURIComponent(String(p.name))
        .replace(/\(/g, "%28").replace(/\)/g, "%29") + ")" : "";
      maps = "geo:" + p.lat + "," + p.lon + "?q=" + p.lat + "," + p.lon + label;
      mapsNew = false;
    } else if (IS_MOBILE) {
      mapsNew = false;
    }
    var osm = "https://www.openstreetmap.org/?mlat=" + p.lat +
              "&mlon=" + p.lon + "#map=" + (p.kind === "region" ? 6 : 12) +
              "/" + p.lat + "/" + p.lon;

    var box = el("div", { class: "place place-" + p.kind });

    box.appendChild(el("div", { class: "place-kind" }, [
      el("span", { class: "place-dot", "aria-hidden": "true" }),
      el("span", { text: KIND_LABEL[p.kind] || "Location" })
    ]));

    if (p.modern) {
      box.appendChild(el("p", { class: "place-modern", text: p.modern }));
    }
    if (p.note) {
      box.appendChild(el("p", { class: "place-note", text: p.note }));
    }

    box.appendChild(el("p", { class: "place-coords", text:
      p.lat.toFixed(4) + "°, " + p.lon.toFixed(4) + "°" +
      (p.mentions ? "  ·  named in " + p.mentions +
        (p.mentions === 1 ? " passage" : " passages") : "") }));

    /* Three ways out to a real map of the world. Google Maps is first and
       says so in full: it was labelled "Maps" and sat third, which is a
       label you have to already know the meaning of, in the position you
       look at last. On a phone both Google links open the app if it is
       installed. */
    var links = el("div", { class: "place-links" }, [
      mapsChip(maps, mapsNew),
      el("a", { class: "chip", href: earth,
                target: "_blank", rel: "noopener noreferrer",
                text: "🌍  Google Earth" }),
      el("a", { class: "chip", href: osm,
                target: "_blank", rel: "noopener noreferrer",
                text: "OpenStreetMap" })
    ]);
    box.appendChild(links);

    box.appendChild(el("p", { class: "place-cite", text:
      "Coordinates from OpenBible.info's Bible Geocoding data, CC BY 4.0, "
      + "parts derived from OpenStreetMap under the ODbL. Many biblical sites "
      + "are identified only tentatively; the label above says how firm this "
      + "one is." }));

    return box;
  }

  var lastFocus = null;

  function showEntry(term, found) {
    closeSheet();
    lastFocus = document.activeElement;
    sheet = el("aside", {
      class: "lex", role: "dialog", "aria-modal": "false",
      "aria-label": "Definition of " + (found ? found.entry.name : term),
      tabindex: "-1"
    });

    var title = found
      ? (found.entry ? found.entry.name : found.place.name)
      : term;

    var head = el("div", { class: "lex-head" }, [
      el("h2", { text: title }),
      el("button", {
        class: "lex-close", "aria-label": "Close definition", text: "✕",
        onclick: closeSheet
      })
    ]);
    sheet.appendChild(head);

    var body = el("div", { class: "lex-body" });
    if (!found) {
      body.appendChild(el("p", { class: "lex-none", text:
        "No entry for “" + term + "” in Easton's Bible Dictionary or in " +
        "the English dictionary. Names from outside the Protestant canon " +
        "are the usual miss." }));
    } else {
      if (found.place) body.appendChild(placeBlock(found.place));

      if (found.entry) {
        body.appendChild(el("p", { class: "lex-text", text: found.entry.text }));
        if (found.dict === "english") {
          body.appendChild(el("p", { class: "lex-cite", text:
            "Webster’s Revised Unabridged Dictionary, 1913. Public domain. "
            + "Shown because Easton’s Bible Dictionary has no entry for this "
            + "word. It says what the word means in English, not what the "
            + "passage means. The text comes by way of Project Gutenberg and "
            + "OPTED." }));
        } else {
          (found.entry.flags || []).forEach(function (f) {
            body.appendChild(el("p", { class: "lex-flag " + f.kind, text: f.note }));
          });
          body.appendChild(el("p", { class: "lex-cite", text:
            "Easton's Bible Dictionary, 1897. Public domain by age, and written "
            + "before modern archaeology; read it as a Victorian reference, not "
            + "as current scholarship." }));
        }
      }

      body.appendChild(el("a", {
        class: "chip", href: "#/search/" + encodeURIComponent(title.split(",")[0]),
        text: "Find every passage mentioning this",
        onclick: closeSheet
      }));
    }
    sheet.appendChild(body);
    document.body.appendChild(sheet);
    sheet.focus();
    announce(found
      ? (found.entry
          ? found.entry.name + ". " + found.entry.text.slice(0, 160)
          : found.place.name)
      : "No dictionary entry for " + term);
  }

  function initLexicon() {
    document.addEventListener("click", function (e) {
      if (e.target.closest(".lex, .tour-card, .tour-invite")) return;
      var reader = e.target.closest(".reader");
      if (!reader) { closeSheet(); return; }
      if (e.target.closest("a")) return;          // let verse links work
      // The verse menu is rendered inside the verse it belongs to, so every
      // click on one of its buttons landed here as well and looked up
      // whatever word was under the cursor. On a screen reader that turned
      // "Saved" into "No dictionary entry for verse": the menu's own
      // announcement was overwritten by the answer to a question nobody had
      // asked. The number that opens the menu is the same case.
      if (e.target.closest(".vmenu, .vnum")) return;
      if (window.getSelection && String(window.getSelection())) return;

      var hit = wordAt(e.clientX, e.clientY);
      if (!hit) return;

      var candidates = phrasesAround(hit);
      var i = 0;
      (function next() {
        if (i >= candidates.length) { showEntry(hit.word, null); return; }
        var term = candidates[i++];
        lookup(term).then(function (found) {
          if (found) showEntry(term, found);
          else next();
        }).catch(function () { next(); });
      })();
    });

    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") { closeSheet(); closeMenu(); }
    });
  }

  /* A word you can only reach with a mouse is a word a keyboard or screen
     reader user cannot look up at all. Two routes in without one:
       d   define the current text selection
       ?   ask for a word by name
     Both are listed in the shortcuts panel so they are discoverable. */
  function initLookupKeys() {
    document.addEventListener("keydown", function (e) {
      if (e.target.matches("input, textarea, select")) return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;

      if (e.key === "d") {
        var sel = String(window.getSelection() || "").trim();
        if (sel) { e.preventDefault(); lookupAndShow(sel); }
        else announce("Select a word first, then press d to define it.");
      }
      if (e.key === "?") {
        e.preventDefault();
        var term = window.prompt("Look up a word or name:");
        if (term) lookupAndShow(term.trim());
      }
    });
  }


  var CAN_HIGHLIGHT = typeof window.Highlight === "function" &&
                      typeof CSS !== "undefined" && !!CSS.highlights;
  var discover = { token: 0, passages: null, work: null, chapter: null,
                   ranges: [], ready: Promise.resolve([]) };

  function forgetMarks() {
    discover.token++;
    discover.passages = null;
    discover.ranges = [];
    if (CAN_HIGHLIGHT) {
      CSS.highlights.delete("tbm-place");
      CSS.highlights.delete("tbm-term");
    }
  }

  function escRe(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }

  /* Every occurrence, as Ranges over the text nodes the chapter is made of.
     `re` must be global; group 2 is the part to mark. */
  function rangesFor(passages, re) {
    var out = [];
    passages.forEach(function (p) {
      var node = p.node;
      if (!node || node.nodeType !== 3) return;
      var text = node.nodeValue, m;
      re.lastIndex = 0;
      while ((m = re.exec(text))) {
        var start = m.index + m[1].length;
        var r = document.createRange();
        r.setStart(node, start);
        r.setEnd(node, start + m[2].length);
        out.push(r);
      }
    });
    return out;
  }

  /* The places this chapter is recorded as naming, found in its text. The
     list is a curated one -- the same references the map draws -- so a name
     here is one somebody checked belongs to this chapter. */
  function markPlaces(passages, workId, idx, token) {
    return getJSON("mentions.json").then(function (table) {
      var keys = table[workId + "/" + idx] || [];
      if (!keys.length) return [];
      var shards = {};
      keys.forEach(function (k) { shards[/^[a-z]/.test(k) ? k[0] : "0"] = true; });
      return Promise.all(Object.keys(shards).map(function (s) {
        return getJSON("places/" + s + ".json").catch(function () { return {}; });
      })).then(function (loaded) {
        var names = Object.create(null);
        loaded.forEach(function (t) {
          keys.forEach(function (k) {
            var p = t[k];
            if (p && p.name && /^[A-Z][A-Za-z’' ]{2,}$/.test(p.name)) names[p.name] = 1;
          });
        });
        var list = Object.keys(names).sort(function (a, b) { return b.length - a.length; });
        if (!list.length || discover.token !== token) return [];
        var re = new RegExp("(^|[^A-Za-z’'])(" + list.map(escRe).join("|") +
                            ")(?![A-Za-z])", "g");
        var ranges = rangesFor(passages, re);
        if (discover.token !== token) return [];
        discover.ranges = ranges;
        if (CAN_HIGHLIGHT && ranges.length) {
          var h = new Highlight();
          ranges.forEach(function (r) { h.add(r); });
          h.priority = 2;
          CSS.highlights.set("tbm-place", h);
        }
        return ranges;
      });
    }).catch(function () { return []; });
  }

  /* Every word in the chapter that has a definition. Only when the reader
     asks, because it fetches the dictionary shards the chapter touches --
     most of the 2.8 MB of them for a long chapter -- and a first visit
     should not pay that for an underline. */
  function markTerms(passages, token) {
    var words = Object.create(null);
    passages.forEach(function (p) {
      if (!p.node || p.node.nodeType !== 3) return;
      (p.node.nodeValue.match(/[A-Za-z][A-Za-z’']{2,}/g) || []).forEach(function (w) {
        var k = normTerm(w);
        if (k && !own(STOP_ANSWERS, k)) words[k] = 1;
      });
    });
    return getJSON("lexicon-aliases.json").catch(function () { return {}; })
      .then(function (al) {
        var keys = Object.keys(words), want = Object.create(null), shards = {};
        keys.forEach(function (k) {
          var t = al[k] || k;
          want[k] = t;
          shards[/^[a-z]/.test(t) ? t[0] : "0"] = true;
          if (!al[k] && /s$/.test(k)) shards[k[0]] = true;
        });
        return Promise.all(Object.keys(shards).map(function (s) {
          return getJSON("lexicon/" + s + ".json").catch(function () { return {}; });
        })).then(function (loaded) {
          var table = Object.create(null);
          loaded.forEach(function (t) { Object.keys(t).forEach(function (k) { table[k] = 1; }); });
          var defined = Object.create(null);
          keys.forEach(function (k) {
            var t = want[k];
            if (table[t] || (/s$/.test(t) && table[t.replace(/s$/, "")]) || table[t + "s"]) {
              defined[k] = 1;
            }
          });
          if (discover.token !== token) return 0;
          var out = [];
          passages.forEach(function (p) {
            if (!p.node || p.node.nodeType !== 3) return;
            var text = p.node.nodeValue, re = /[A-Za-z][A-Za-z’']{2,}/g, m;
            while ((m = re.exec(text))) {
              if (!defined[normTerm(m[0])]) continue;
              var r = document.createRange();
              r.setStart(p.node, m.index);
              r.setEnd(p.node, m.index + m[0].length);
              out.push(r);
            }
          });
          if (CAN_HIGHLIGHT) {
            var h = new Highlight();
            out.forEach(function (r) { h.add(r); });
            h.priority = 1;
            CSS.highlights.set("tbm-term", h);
          }
          return out.length;
        });
      }).catch(function () { return 0; });
  }

  function discoveryLegend() {
    /* The wide wording is for rooms with space. On a phone the legend shares
       the chapter heading's line (see .reader > .reader-legend), so it says
       the same two things in about half the characters. */
    return el("div", { class: "reader-legend" }, [
      el("span", { class: "legend-term", text: "Tap any word" }),
      el("span", { class: "legend-wide", text: " for its definition. " }),
      el("span", { class: "legend-short", "aria-hidden": "true", text: " \u00b7 " }),
      el("span", { class: "legend-pin", "aria-hidden": "true", text: "\ud83d\udccd" }),
      el("span", { class: "legend-place" }, ["Dotted", el("span", { class: "legend-wide", text: " names" })]),
      el("span", { class: "legend-short", text: " = map" }),
      el("span", { class: "legend-wide", text: " are places: tap one" }),
      el("span", { class: "legend-long", text: ", then Open in Google Maps" }),
      el("span", { class: "legend-wide", text: "." })
    ]);
  }

  /* Wires one rendered chapter: the underlines, the switch for the
     dictionary ones, and the line that explains them. */
  function discoverChapter(passages, workId, idx, controls) {
    forgetMarks();
    discover.passages = passages;
    discover.work = workId;
    discover.chapter = idx;
    var token = discover.token;
    discover.ready = markPlaces(passages, workId, idx, token);

    /* Not on a phone: every word there is tappable anyway, and the row of
       controls has a height budget. */
    if (CAN_HIGHLIGHT && !phone()) {
      var on = store.get("mark-terms", false);
      var chip = el("button", {
        class: "chip chip-terms", type: "button", "aria-pressed": on ? "true" : "false",
        text: "Underline defined words",
        title: "Underline every word in this chapter that has a dictionary entry",
        onclick: function (e) {
          on = !on;
          store.set("mark-terms", on);
          e.currentTarget.setAttribute("aria-pressed", on ? "true" : "false");
          if (on) {
            announce("Finding the defined words…");
            markTerms(passages, token).then(function (n) {
              announce(n + " defined " + (n === 1 ? "word" : "words") + " underlined.");
            });
          } else if (discover.token === token) {
            CSS.highlights.delete("tbm-term");
          }
        }
      });
      controls.appendChild(chip);
      if (on) markTerms(passages, token);
    }
    return discoveryLegend();
  }

  /* ---------------- the tour ---------------- */

  var tour = null;

  function reducedMotion() {
    return !!(window.matchMedia &&
              window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }

  function tourSeen() { return store.get("tour", null); }
  function tourMark(v) { store.set("tour", v); }

  function rectOf(t) {
    if (!t) return null;
    /* A highlighted place is a Range. Prefer a fragment that is actually
       on screen: its union rectangle can include several lines and extend
       beyond the viewport even when the word itself is visible. */
    if (t.startContainer && t.getClientRects) {
      var fragments = t.getClientRects();
      for (var i = 0; i < fragments.length; i++) {
        var fragment = fragments[i];
        if (fragment.width && fragment.height &&
            fragment.bottom > 0 && fragment.top < window.innerHeight) return fragment;
      }
      if (fragments.length) return fragments[0];
    }
    var r = t.getBoundingClientRect ? t.getBoundingClientRect() : null;
    if ((!r || (!r.width && !r.height)) && t.getClientRects) {
      r = t.getClientRects()[0] || null;
    }
    /* A Range can briefly lose its own box during layout. The verse remains
       a stable, visible fallback target rather than hiding the tour ring. */
    if ((!r || (!r.width && !r.height)) && t.startContainer &&
        t.startContainer.parentElement) {
      r = t.startContainer.parentElement.getBoundingClientRect();
    }
    return r && (r.width || r.height) ? r : null;
  }

  function waitFor(test, ms) {
    return new Promise(function (resolve) {
      var t0 = Date.now();
      (function tick() {
        var v = test();
        if (v) return resolve(v);
        if (Date.now() - t0 > ms) return resolve(null);
        setTimeout(tick, 80);
      })();
    });
  }

  function tourSteps() {
    var place = discover.ranges[0] || null;
    var placeName = place ? String(place) : null;
    var steps = [];

    steps.push({
      title: place ? "Tap any word" : "Tap any word to define it",
      text: (place
        ? "Names come from Easton’s Bible Dictionary (1897). An ordinary word it does not have is answered from Webster’s dictionary of 1913. " +
          "Try it on “" + placeName + "”, the place picked out below. "
        : "Names come from Easton’s Bible Dictionary (1897). An ordinary word it does not have is answered from Webster’s dictionary of 1913. ") +
        "Press Next and the panel opens by itself.",
      target: function () { return place || document.querySelector(".reader .v"); },
      before: function () { return Promise.resolve(); },
      after: function () {
        if (!placeName) return Promise.resolve();
        lookupAndShow(placeName);
        return waitFor(function () {
          return document.querySelector(".lex .place-links .chip.primary");
        }, 4000);
      }
    });

    if (place) steps.push({
      title: "Places open on Google Maps",
      text: "A place’s panel has an Open in Google Maps button (and Google Earth). " +
            "It opens the Maps app on a phone, or Google Maps in a new tab on a computer; this site sends nothing to Google until you press it.",
      target: function () { return document.querySelector(".lex .place-links .chip.primary"); },
      after: function () { closeSheet(); return Promise.resolve(); }
    });

    steps.push({
      title: "Or see the whole chapter on a map",
      text: "Every chapter has a map of the places it names. " +
            "Dotted names in the text are the same places.",
      target: function () { return document.querySelector(".chapter-map > summary"); },
      before: function () {
        var s = document.querySelector(".chapter-map");
        if (s) s.scrollIntoView({ block: "center" });
        return Promise.resolve();
      }
    });

    steps.push({
      title: "Listen, and read at night",
      text: "Listen reads the chapter aloud in an AI voice, not a person. " +
            "The ◐ button in the header switches light and dark. Press L to listen.",
      target: function () {
        return document.querySelector("[data-listen]:not([disabled])") ||
               document.getElementById("theme");
      }
    });

    steps.push({
      title: "Keep your place",
      text: "Save the chapter, or tap any verse number to save that verse or write in your diary. " +
            "It stays on this device; no account needed. An optional account only syncs it.",
      target: function () { return document.querySelector(".reader-controls"); }
    });

    return steps;
  }

  function endTour(how) {
    if (!tour) return;
    var t = tour;
    tour = null;
    t.nodes.forEach(function (n) { if (n.parentNode) n.parentNode.removeChild(n); });
    window.removeEventListener("scroll", t.onMove, true);
    window.removeEventListener("resize", t.onMove);
    document.removeEventListener("keydown", t.onKey, true);
    closeSheet();
    tourMark(how);
    if (t.opener && document.contains(t.opener)) t.opener.focus();
    announce(how === "done" ? "Tour finished." : "Tour closed. Take the tour any time from the footer.");
  }

  function placeTour() {
    if (!tour) return;
    var t = tour.step.target ? tour.step.target() : null;
    var r = rectOf(t);
    var ring = tour.ring, card = tour.card;
    if (r && (r.top < 0 || r.bottom > window.innerHeight)) {
      var node = t.nodeType === 1 ? t : (t.startContainer && t.startContainer.parentElement);
      if (node && node.scrollIntoView) {
        node.scrollIntoView({ block: "center", behavior: "auto" });
        r = rectOf(tour.step.target ? tour.step.target() : t);
      }
    }
    if (!r) { ring.hidden = true; card.className = "tour-card tour-bottom"; return; }
    ring.hidden = false;
    var pad = 4;
    ring.style.left = Math.max(0, r.left - pad) + "px";
    ring.style.top = Math.max(0, r.top - pad) + "px";
    ring.style.width = (r.width + pad * 2) + "px";
    ring.style.height = (r.height + pad * 2) + "px";
    /* The card goes to whichever edge the target is not near, so it never
       covers the thing it is describing. */
    var mid = r.top + r.height / 2;
    card.className = "tour-card " + (mid > window.innerHeight * 0.5 ? "tour-top" : "tour-bottom");
  }

  function showStep(i) {
    if (!tour) return;
    var steps = tour.steps, s = steps[i];
    tour.i = i; tour.step = s;
    var go = function () {
      if (!tour || tour.i !== i) return;
      var t = s.target ? s.target() : null;
      if (t) {
        var node = t.nodeType === 1 ? t : (t.startContainer && t.startContainer.parentElement);
        if (node && node.scrollIntoView) {
          node.scrollIntoView({ block: "center", behavior: "auto" });
        }
      }
      tour.title.textContent = s.title;
      tour.text.textContent = s.text;
      tour.count.textContent = "Step " + (i + 1) + " of " + steps.length;
      tour.dots.forEach(function (d, k) {
        d.className = "tour-dot" + (k === i ? " is-here" : k < i ? " is-done" : "");
      });
      tour.back.hidden = i === 0;
      tour.next.textContent = i === steps.length - 1 ? "Done" : "Next";
      tour.live.textContent = "Step " + (i + 1) + " of " + steps.length + ": " + s.title + ". " + s.text;
      placeTour();
      setTimeout(placeTour, reducedMotion() ? 0 : 350);
      tour.next.focus({ preventScroll: true });
    };
    (s.before ? s.before() : Promise.resolve()).then(go);
  }

  function advance(delta) {
    if (!tour) return;
    var i = tour.i, s = tour.step;
    var j = i + delta;
    if (j >= tour.steps.length) { endTour("done"); return; }
    if (j < 0) return;
    var run = delta > 0 && s.after ? s.after() : Promise.resolve();
    tour.busy = true;
    run.then(function () { tour.busy = false; showStep(j); });
  }

  function buildTour(opener) {
    var steps = tourSteps();
    var title = el("h2", { class: "tour-title", id: "tour-title" });
    var text = el("p", { class: "tour-text", id: "tour-text" });
    var count = el("span", { class: "tour-count" });
    var live = el("p", { class: "tour-live", "aria-live": "polite" });
    var dots = steps.map(function () { return el("span", { class: "tour-dot" }); });
    var back = el("button", { type: "button", class: "chip tour-back", text: "Back",
                              onclick: function () { advance(-1); } });
    var next = el("button", { type: "button", class: "chip primary tour-next", text: "Next",
                              onclick: function () { advance(1); } });
    var skip = el("button", { type: "button", class: "tour-skip", text: "Skip the tour",
                              onclick: function () { endTour("skipped"); } });
    var card = el("section", {
      class: "tour-card tour-bottom", role: "dialog", "aria-modal": "false",
      "aria-labelledby": "tour-title", "aria-describedby": "tour-text"
    }, [
      el("button", { type: "button", class: "tour-x", "aria-label": "Close the tour", text: "\u00d7",
                     onclick: function () { endTour("skipped"); } }),
      el("div", { class: "tour-head" }, [count, el("span", { class: "tour-dots", "aria-hidden": "true" }, dots)]),
      title, text,
      el("div", { class: "tour-actions" }, [skip, el("span", { class: "tour-spacer" }), back, next]),
      live
    ]);
    var ring = el("div", { class: "tour-ring", "aria-hidden": "true" });
    ring.hidden = true;

    var onMove = function () { placeTour(); };
    var onKey = function (e) {
      if (!tour) return;
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); endTour("skipped"); return; }
      if (e.target.closest && !e.target.closest(".tour-card")) return;
      if (e.key === "ArrowRight") { e.preventDefault(); e.stopPropagation(); if (!tour.busy) advance(1); }
      if (e.key === "ArrowLeft") { e.preventDefault(); e.stopPropagation(); if (!tour.busy) advance(-1); }
    };
    window.addEventListener("scroll", onMove, true);
    window.addEventListener("resize", onMove);
    document.addEventListener("keydown", onKey, true);

    document.body.appendChild(ring);
    document.body.appendChild(card);
    tour = { steps: steps, i: 0, step: steps[0], ring: ring, card: card, title: title,
             text: text, count: count, dots: dots, back: back, next: next, live: live,
             nodes: [ring, card], onMove: onMove, onKey: onKey, opener: opener, busy: false };
    showStep(0);
  }

  /* Opens the demonstration chapter -- Jonah 1 names Joppa, Nineveh and
     Tarshish, three places with definitions, in one short chapter -- unless
     the reader is already on a chapter that names a place. */
  function startTour(opener) {
    if (tour) return;
    removeInvite();
    var onDemo = /^#\/read\/jonah\/0\b/.test(location.hash);
    if (!onDemo) location.hash = "#/read/jonah/0";
    waitFor(function () {
      return document.querySelector(".reader .v") && discover.work === "jonah" &&
             discover.passages ? true : null;
    }, 8000).then(function (ok) {
      if (!ok) { announce("The tour needs the chapter to load first."); return; }
      return discover.ready.then(function () { buildTour(opener || null); });
    });
  }

  var introDone = Promise.resolve();
  var introLayer = null;

  function introWanted() {
    var nav = window.navigator || {};
    if (nav.webdriver) return false;
    if (/bot|crawl|spider|slurp|lighthouse|headless|preview/i.test(nav.userAgent || "")) return false;
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return false;
    return true;
  }

  function onFrontPage() {
    var h = location.hash || "";
    return h === "" || h === "#" || h === "#/";
  }

  function playIntro() {
    if (introLayer) return introDone;
    /* The book is the logo: the favicon's navy and gold mark on a navy
       cover, "The Book" in the wordmark's serif set in the og-card's gold,
       and the og-card's rule. Pages carry faint lines of type. When it is
       open, "Truth" -- the last word of the og-card's motto -- rises out of
       the gutter with a gold glow before the fade. */
    var logo = function (cls) {
      return el("img", { class: cls, src: "assets/favicon.svg", alt: "", width: "64", height: "64",
                         decoding: "async", draggable: "false" });
    };
    var lines = function () { return el("div", { class: "intro-lines" }); };
    var leaves = [0, 1, 2].map(function (k) {
      return el("div", { class: "intro-leaf intro-leaf-" + k }, [
        el("div", { class: "intro-face intro-face-front" }, [lines()]),
        el("div", { class: "intro-face intro-face-back" }, [lines()])
      ]);
    });
    var cover = el("div", { class: "intro-cover" }, [
      el("div", { class: "intro-face intro-face-front intro-cover-front" }, [
        logo("intro-cover-mark"),
        el("span", { class: "intro-cover-title", text: "The Book" }),
        el("span", { class: "intro-rule" }),
        el("span", { class: "intro-cover-motto", text: "Scripture \u2022 History \u2022 Truth" })
      ]),
      el("div", { class: "intro-face intro-face-back intro-cover-inside" })
    ]);
    var page = el("div", { class: "intro-page" }, [lines()]);
    var left = el("div", { class: "intro-left" }, [lines()]);
    var truth = el("div", { class: "intro-truth" }, [el("span", { text: "Truth" })]);
    var resolve;
    introDone = new Promise(function (r) { resolve = r; });
    var finished = false, timer = null;
    function finish() {
      if (finished) return;
      finished = true;
      clearTimeout(timer);
      store.set("intro", "seen");
      layer.classList.add("is-out");
      setTimeout(function () {
        if (layer.parentNode) layer.parentNode.removeChild(layer);
        document.removeEventListener("keydown", onKey, true);
        introLayer = null;
        resolve();
      }, 350);
    }
    // A tap during the opening opens it the rest of the way: the animation
    // jumps to its last frame and the fade starts.
    var hurried = false;
    function hurry() {
      if (finished || hurried) return;
      hurried = true;
      // Straight to the open book with the word up, a moment to see it, out.
      layer.classList.add("is-open-now");
      clearTimeout(timer);
      timer = setTimeout(finish, 300);
    }
    function onKey(e) {
      if (e.key === "Escape" || e.key === "Enter" || e.key === " ") { e.preventDefault(); hurry(); }
    }
    var skip = el("button", { type: "button", class: "intro-skip", text: "Skip",
      onclick: function (e) { e.stopPropagation(); hurry(); } });
    var layer = el("div", { class: "intro", role: "presentation", onclick: hurry }, [
      el("div", { class: "intro-book", "aria-hidden": "true" },
         [left, page].concat(leaves).concat([cover, truth])),
      skip
    ]);
    introLayer = layer;
    document.body.appendChild(layer);
    document.addEventListener("keydown", onKey, true);
    // 0.15 s still, cover 0.7 s, three leaves overlapping, "Truth" rises
    // from 0.95 s and glows, fade from 2.05 s: gone by 2.4 s.
    timer = setTimeout(finish, 2050);
    return introDone;
  }

  function initIntro() {
    var brand = document.querySelector(".brand");
    if (brand) brand.addEventListener("click", function (e) {
      if (!onFrontPage() || !introWanted()) return;
      e.preventDefault();
      window.scrollTo(0, 0);
      playIntro();
    });
    if (store.get("intro", null) !== null || !onFrontPage() || !introWanted()) return;
    playIntro();
  }

  var invite = null;
  function removeInvite() {
    if (invite && invite.parentNode) invite.parentNode.removeChild(invite);
    invite = null;
    document.body.classList.remove("has-tour-invite");
  }

  /* Optional 30-second tour: never auto-pops over the page. Available on
     demand from the hero button and the footer link. */
  function initTour() {
    var replay = document.getElementById("tour-replay");
    if (replay) replay.addEventListener("click", function (e) { startTour(e.currentTarget); });
    document.addEventListener("click", function (e) {
      var t = e.target.closest && e.target.closest("[data-tour]");
      if (t) { e.preventDefault(); startTour(t); }
    });
  }

  function initInstall() {
    var box = document.getElementById("foot-install");
    var btn = document.getElementById("install-app");
    if (!box || !btn) return;

    var nav = window.navigator || {};
    var standalone = (window.matchMedia &&
      window.matchMedia("(display-mode: standalone)").matches) ||
      nav.standalone === true;
    if (standalone) return;

    var ua = nav.userAgent || "";
    var ios = /iPhone|iPad|iPod/.test(ua) ||
      (/Macintosh/.test(ua) && nav.maxTouchPoints > 1);
    var safari = /Safari\//.test(ua) && !/CriOS|FxiOS|EdgiOS|OPiOS|GSA\//.test(ua);
    var deferred = null, panel = null;

    function show(label) { btn.textContent = label; box.hidden = false; }
    function closePanel(refocus) {
      if (!panel) return;
      document.removeEventListener("keydown", onKey);
      if (panel.parentNode) panel.parentNode.removeChild(panel);
      panel = null;
      btn.setAttribute("aria-expanded", "false");
      if (refocus) btn.focus();
    }
    function onKey(e) { if (e.key === "Escape") closePanel(true); }

    function openPanel() {
      var close = el("button", { type: "button", class: "tour-x",
        "aria-label": "Close", text: "\u00d7", onclick: function () { closePanel(true); } });
      panel = el("aside", { class: "install-panel", role: "dialog",
                            "aria-label": "Install The Book" }, [
        close,
        el("p", { class: "install-title" }, [el("strong", { text: "Install The Book" })]),
        el("p", { class: "install-text", text:
          "Tap Share \u2191 in Safari\u2019s toolbar, then Add to Home Screen. " +
          "It opens full-screen from your home screen, like an app." }),
        el("div", { class: "tour-actions" }, [
          el("button", { type: "button", class: "chip primary", text: "Got it",
            onclick: function () { closePanel(true); } })
        ])
      ]);
      document.body.appendChild(panel);
      btn.setAttribute("aria-expanded", "true");
      document.addEventListener("keydown", onKey);
      close.focus();
    }

    window.addEventListener("beforeinstallprompt", function (e) {
      e.preventDefault();
      deferred = e;
      show("Install app");
    });
    window.addEventListener("appinstalled", function () {
      deferred = null;
      closePanel(false);
      box.hidden = true;
      announce("The Book is installed.");
    });

    if (ios && safari) {
      show("Install");
      btn.setAttribute("aria-haspopup", "dialog");
      btn.setAttribute("aria-expanded", "false");
    }

    btn.addEventListener("click", function () {
      if (deferred) {
        var d = deferred;
        deferred = null;
        box.hidden = true;
        d.prompt();
        return;
      }
      if (panel) closePanel(true); else openPanel();
    });
  }

  /* ================================================================
     SEARCH
     ================================================================ */

  /* --8<-- fold: start --8<-- */
  var TOKEN = /[a-z0-9]+/g;

  /* NFKD leaves these alone -- they are letters in their own right, not
     accented forms of anything -- so without expanding them by hand a reader
     typing "Caesar" never meets "Cæsar". */
  var LIGATURES = {
    "æ": "ae", "œ": "oe", "ß": "ss", "ð": "d", "þ": "th",
    "ø": "o", "đ": "d", "ł": "l", "ħ": "h", "ŋ": "ng"
  };
  var LIGATURE_RE = /[æœßðþøđłħŋ]/g;
  var CURLY_RE = /[‘’ʼʻ]/g;
  var COMBINING_RE = /[\u0300-\u036f]/g;

  function fold(s) {
    return String(s)
      .toLowerCase()
      .replace(CURLY_RE, "'")
      .replace(LIGATURE_RE, function (c) { return LIGATURES[c]; })
      .normalize("NFKD")
      .replace(COMBINING_RE, "");
  }

  /* The words the index files, and the words a query is looked up as. */
  function tokenise(s) {
    return (fold(s).match(TOKEN) || []);
  }

  /* The key a lexicon entry or a place is filed under. Unlike a search token
     this keeps the spaces, because the headwords are phrases, and drops the
     apostrophe rather than splitting on it, so "Rachel's tomb" and "Rachels
     tomb" are one entry. */
  function normTerm(s) {
    return fold(s).replace(/'/g, "")
            .replace(/[^a-z0-9 ]+/g, "").replace(/\s+/g, " ").trim();
  }
  /* --8<-- fold: end --8<-- */

  var STOP_ANSWERS = {
    the: 1, and: 1, but: 1, for: 1, not: 1, all: 1, any: 1, are: 1, was: 1,
    were: 1, that: 1, this: 1, with: 1, from: 1, into: 1, unto: 1, they: 1,
    them: 1, their: 1, you: 1, your: 1, his: 1, her: 1, him: 1, she: 1,
    who: 1, what: 1, when: 1, why: 1, how: 1, shall: 1, will: 1, have: 1,
    has: 1, had: 1, out: 1, one: 1, two: 1, said: 1, say: 1, saith: 1
  };

  function own(table, key) {
    return Object.prototype.hasOwnProperty.call(table, key) ? table[key] : null;
  }

  function tooCommonToAnswer(key) {
    return key.indexOf(" ") === -1 && !!own(STOP_ANSWERS, key);
  }


  /* Forms a prefix of the title cannot reach. A convenience list rather
     than a claim about anything: the resolver works without it and simply
     answers fewer of the ways people write a reference. Everything that is
     already a prefix of a title word -- gen, ex, isa, ps, rev, prov, cor,
     tim, thess -- needs no entry and has none. */
  var REF_ALIASES = {
    mt: "matthew", mk: "mark", lk: "luke", jn: "john",
    dt: "deuteronomy", jas: "james", phlm: "philemon",
    song: "song", sos: "song"
  };

  function refWords(s) {
    return fold(s).replace(/[^a-z0-9 ]+/g, " ").split(/\s+/).filter(Boolean);
  }

  /* Does this work's title answer to the words the reader typed?

     Word by word and by prefix, so "1 cor" reaches "1 CORINTHIANS" and
     "isaiah" reaches all three Isaiahs -- which is wanted, because the
     chapter number decides between them a moment later. */
  function titleAnswersTo(title, want) {
    var have = refWords(title);
    return want.every(function (w, i) {
      var probe = REF_ALIASES[w] || w;
      // A leading numeral has to be the work's own numeral, or "1 John"
      // matches "2 John" and "3 John" as happily.
      if (/^\d+$/.test(probe)) return have.indexOf(probe) !== -1;
      return have.some(function (h) { return h.indexOf(probe) === 0; });
    });
  }

  /* Parse "Job 38", "Psalm 23:4", "1 Cor 13", "Isaiah 40", or a bare book
     name, and return every place in the volume it could mean. */
  function resolveReference(manifest, query) {
    var m = String(query).trim()
      .match(/^([0-9]?\s*[A-Za-z][A-Za-z'’.\- ]*?)\s*(?:(\d+)\s*(?:[:.]\s*(\d+))?)?$/);
    if (!m) return [];

    var want = refWords(m[1]);
    if (!want.length) return [];
    /* A title match is by prefix, so a single common word matches on the
       article: "the" answered with the Song of the Sea, both Enochs, Bel
       and the Dragon and two more, under a heading saying that could be any
       of these. It could not. The same guard the other answers use, and for
       the same reason -- a phrase is somebody being specific, one very
       common word is not. */
    if (tooCommonToAnswer(normTerm(m[1]))) return [];
    var chapter = m[2] ? parseInt(m[2], 10) : null;
    var verse = m[3] ? parseInt(m[3], 10) : null;

    var hits = [];
    manifest.sections.forEach(function (section) {
      section.works.forEach(function (work) {
        if (!work.chapters) return;              // an entry with no text
        if (!titleAnswersTo(work.title, want)) return;
        hits.push({ work: work, section: section, chapter: chapter, verse: verse });
      });
    });

    // A bare book name: offer each work it names, at its first chapter.
    if (chapter === null) {
      return hits.slice(0, 6).map(function (h) {
        return { workId: h.work.id, title: h.work.title, section: h.section,
                 idx: 0, label: null, verse: null, caution: h.work.caution };
      });
    }
    return hits;
  }

  /* The chapter labels live in the work file rather than the manifest, so
     which of the matched works actually carries "Chapter 40" is a question
     that needs the file. Asked for all of them at once, and only for the
     handful a name can match. */
  function locateReference(hits) {
    if (!hits.length || hits[0].label !== undefined) {
      return Promise.resolve(hits);            // bare book name, already done
    }
    return Promise.all(hits.slice(0, 6).map(function (h) {
      return getJSON("works/" + h.work.id + ".json").catch(function () { return null; });
    })).then(function (files) {
      var out = [];
      files.forEach(function (file, i) {
        if (!file || !file.chapters) return;
        var h = hits[i];
        file.chapters.forEach(function (c, idx) {
          // The printed number, taken off the label rather than the index,
          // which is what makes Isaiah 40 land in the second Isaiah.
          var n = c.n;
          if (n === null || n === undefined) {
            var got = String(c.label || "").match(/(\d+)/);
            n = got ? parseInt(got[1], 10) : null;
          }
          if (n !== h.chapter) return;
          out.push({ workId: h.work.id, title: h.work.title, section: h.section,
                     idx: idx, label: c.label, verse: h.verse,
                     caution: h.work.caution, name: h.name || null });
        });
      });
      return out;
    });
  }


  function slugify(s) {
    return String(s).toLowerCase().replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "");
  }

  /* Which divisions add up to which testament. Named rather than computed:
     canon.json's divisions are a flat list and nothing in it says that the
     Gospels are in the New Testament and the Torah is not, because for the
     table that file draws the question never comes up. */
  var OT_DIVISIONS = ["Torah", "Former Prophets", "Latter Prophets",
                      "The Twelve", "Writings"];
  var NT_DIVISIONS = ["Gospels", "Acts", "Pauline epistles",
                      "General epistles", "Apocalypse"];

  /* The whole table, built once per page from the two files that already
     know the answers. Keyed by slug, and one flat namespace: a section slug
     and a division slug have never collided, and add() refuses the second
     comer if they ever do rather than quietly redefining the first. */
  function buildCollections(manifest, canon) {
    var table = {}, order = [];

    function add(id, title, note, works, kind) {
      if (!id || own(table, id) || !works || !works.length) return;
      table[id] = { id: id, title: title, note: note || "",
                    works: works, kind: kind };
      order.push(id);
    }

    /* The volume's own arrangement. Sections with no text under them -- the
       file map, the appendices, the front matter -- are headings rather than
       collections and are not offered as somewhere to go. */
    manifest.sections.forEach(function (s) {
      var ids = s.works.filter(function (w) { return !!w.chapters; })
                       .map(function (w) { return w.id; });
      var name = s.name || s.title || "";
      add(s.id, titleCase(name),
          s.roman ? "Section " + s.roman + (s.dates ? " · " + s.dates : "")
                  : (s.dates || ""),
          ids, "section");
    });

    if (!canon || !canon.books) return { table: table, order: order };

    /* How the printed Bibles divide themselves. A division's works are the
       works this volume prints for the books in it -- Isaiah's three among
       them, which is the whole reason this is read off canon.json rather
       than off a list of titles somebody typed. */
    var byDivision = {}, divisionOrder = [], bookCount = {};
    canon.books.forEach(function (b) {
      if (!b.works || !b.works.length) return;      // not in this volume
      if (!byDivision[b.division]) {
        byDivision[b.division] = [];
        divisionOrder.push(b.division);
        bookCount[b.division] = 0;
      }
      bookCount[b.division]++;
      b.works.forEach(function (w) {
        if (byDivision[b.division].indexOf(w) === -1) {
          byDivision[b.division].push(w);
        }
      });
    });

    function splitNote(books, works) {
      if (works <= books) return "As the canons divide themselves";
      return books + " books, printed here as " + works + ": this edition " +
             "sets the parts of a book that were written at different times " +
             "under their own dates.";
    }

    divisionOrder.forEach(function (d) {
      add(slugify(d), titleCase(d),
          splitNote(bookCount[d], byDivision[d].length),
          byDivision[d], "division");
    });

    function union(divisions) {
      var seen = {}, out = [];
      divisions.forEach(function (d) {
        (byDivision[d] || []).forEach(function (w) {
          if (!seen[w]) { seen[w] = 1; out.push(w); }
        });
      });
      return out;
    }
    function books(divisions) {
      var n = 0;
      divisions.forEach(function (d) { n += bookCount[d] || 0; });
      return n;
    }

    /* The Old Testament is the one collection here whose extent is a
       question rather than a fact, so the note says so instead of the title
       quietly picking a side: these are the books every Old Testament has,
       and three of the five canons add the deuterocanon to them. */
    var otWorks = union(OT_DIVISIONS), otBooks = books(OT_DIVISIONS);
    add("old-testament", "The Old Testament",
        "The Torah, the Prophets and the Writings — the " + otBooks +
        " books every Old Testament holds, printed here as " +
        otWorks.length + ". The Catholic, Orthodox and Ethiopian canons add " +
        "the deuterocanon to these.",
        otWorks, "testament");
    add("new-testament", "The New Testament",
        "The twenty-seven books every canon receives, in the order they " +
        "were written rather than the order they are bound.",
        union(NT_DIVISIONS), "testament");

    return { table: table, order: order };
  }

  var COLLECTION_ALIASES = {
    "new testament": ["new-testament", "section-ix-new-testament-writings"],
    "nt": ["new-testament"],
    "the new testament": ["new-testament", "section-ix-new-testament-writings"],
    "old testament": ["old-testament"],
    "ot": ["old-testament"],
    "the old testament": ["old-testament"],
    "hebrew bible": ["old-testament"],
    "hebrew scriptures": ["old-testament"],
    "torah": ["torah"],
    "pentateuch": ["torah"],
    "the pentateuch": ["torah"],
    "five books of moses": ["torah"],
    "books of moses": ["torah"],
    "law of moses": ["torah"],
    "the law": ["torah"],
    "gospels": ["gospels"],
    "the gospels": ["gospels"],
    "four gospels": ["gospels"],
    "the four gospels": ["gospels"],
    "prophets": ["latter-prophets", "the-twelve", "former-prophets"],
    "the prophets": ["latter-prophets", "the-twelve", "former-prophets"],
    "neviim": ["former-prophets", "latter-prophets", "the-twelve"],
    "major prophets": ["latter-prophets"],
    "minor prophets": ["the-twelve"],
    "twelve prophets": ["the-twelve"],
    "the twelve": ["the-twelve"],
    "writings": ["writings"],
    "ketuvim": ["writings"],
    "epistles": ["pauline-epistles", "general-epistles"],
    "the epistles": ["pauline-epistles", "general-epistles"],
    "letters": ["pauline-epistles", "general-epistles"],
    "pauline epistles": ["pauline-epistles"],
    "epistles of paul": ["pauline-epistles"],
    "letters of paul": ["pauline-epistles"],
    "pauls letters": ["pauline-epistles"],
    "pauls epistles": ["pauline-epistles"],
    "general epistles": ["general-epistles"],
    "catholic epistles": ["general-epistles"],
    "deuterocanon": ["deuterocanon"],
    "deuterocanonical": ["deuterocanon"],
    "deuterocanonical books": ["deuterocanon"],
    "apocrypha": ["deuterocanon", "new-testament-apocrypha"],
    "the apocrypha": ["deuterocanon", "new-testament-apocrypha"],
    "nt apocrypha": ["new-testament-apocrypha"],
    "new testament apocrypha": ["new-testament-apocrypha"],
    "apostolic fathers": ["the-apostolic-fathers"],
    "church fathers": ["the-apostolic-fathers"],
    "hermas": ["the-shepherd-of-hermas"],
    "shepherd of hermas": ["the-shepherd-of-hermas"],
    "the shepherd": ["the-shepherd-of-hermas"],
    "ignatius": ["the-epistles-of-ignatius-of-antioch"],
    "epistles of ignatius": ["the-epistles-of-ignatius-of-antioch"],
    "twelve patriarchs": ["the-testaments-of-the-twelve-patriarchs"],
    "testaments of the twelve patriarchs": ["the-testaments-of-the-twelve-patriarchs"],
    "apocalypse": ["apocalypse"],
    "acts": ["acts"]
  };

  /* Answer a query with collections, by three routes: the alias table, the
     slug itself -- so a URL that names one can be typed back in -- and a
     prefix match on the title, which is what reaches "eighth-century
     prophetic books" without an alias per era. */
  function resolveCollections(collections, query) {
    var key = normTerm(query);
    if (!key || !collections || tooCommonToAnswer(key)) return [];

    var out = [], seen = {};
    function take(id) {
      var c = own(collections.table, id);
      if (!c || own(seen, id)) return;
      seen[id] = 1;
      out.push(c);
    }

    (own(COLLECTION_ALIASES, key) || []).forEach(take);
    take(key);
    take(slugify(key));

    if (!out.length) {
      collections.order.forEach(function (id) {
        var c = collections.table[id];
        var title = normTerm(c.title);
        /* From the front, and ending where a word ends: "gospel" reaches
           "Gospels" -- the plural is one word grown, not a different one --
           and "gos" reaches nothing, because a prefix of a word is not a
           name anybody typed on purpose. */
        if (key.length < 4 || title.lastIndexOf(key, 0) !== 0) return;
        var after = title.charAt(key.length);
        if (after === "" || after === " " || after === "s") take(id);
      });
    }
    return out.slice(0, 4);
  }


  /* The pages this site has, and the words that should reach them. Titles
     are the ones the pages carry; the extra words are the ones a reader
     types instead. */
  var SITE_PAGES = [
    { href: "#/contents", title: "Contents",
      note: "Every work in the volume, chronological or canonical",
      words: "contents index table of contents all books every book list of books browse" },
    { href: "#/canons", title: "Which books belong to whom",
      note: "The five canons side by side",
      words: "canon canons which books bible comparison catholic protestant orthodox ethiopian jewish tanakh deuterocanonical" },
    { href: "#/timeline", title: "The timeline",
      note: "Every work drawn on one axis",
      words: "timeline chronology dates when written order date" },
    { href: "#/threads", title: "Threads",
      note: "Questions the library argues with itself about",
      words: "threads topics themes questions subjects" },
    { href: "#/method", title: "How the dating was decided",
      note: "What the chronological order rests on",
      words: "method dating how dated scholarship why this order sources" },
    { href: "#/accuracy", title: "The accuracy report",
      note: "What the parse got wrong, and what was removed",
      words: "accuracy errors report findings removals splices corrections mistakes" },
    { href: "#/saved", title: "Saved",
      note: "Verses you have kept",
      words: "saved bookmarks kept favourites favorites my verses highlights" },
    { href: "#/account", title: "Account",
      note: "Optional: keep your place and notes across devices",
      words: "account sign login log signin sync devices email" }
  ];

  function resolveSitePages(query) {
    var key = normTerm(query);
    if (!key || key.length < 3 || tooCommonToAnswer(key)) return [];
    return SITE_PAGES.filter(function (p) {
      if (key.length > 3 && normTerm(p.title).lastIndexOf(key, 0) === 0) return true;
      // Any whole word of the page's own vocabulary, from the front, so
      // "canon" reaches the canons page and "can" does not.
      return (" " + p.words + " ").indexOf(" " + key + " ") !== -1;
    }).slice(0, 3);
  }

  /* Threads, matched on the question they ask as well as on their title,
     because the title is a question and a reader types questions. */
  function resolveThreads(threads, query) {
    var key = normTerm(query);
    if (!key || key.length < 3 || !threads || tooCommonToAnswer(key)) return [];
    return threads.filter(function (t) {
      var hay = " " + normTerm((t.title || "") + " " + (t.question || "")) + " ";
      // Whole words, so "dead" reaches "Where do the dead go?" and does not
      // also reach every thread with "deadly" in its question.
      return hay.indexOf(" " + key + " ") !== -1;
    }).slice(0, 3);
  }

  /* Manuscript witnesses. The name a reader types is rarely the name the
     file carries -- "dead sea scrolls" is not the name of any of them, and
     is what two of them are -- so each is matched on its name, on where it
     was found, and on the words below. */
  var WITNESS_WORDS = {
    "1qisa": "dead sea scrolls qumran isaiah scroll great isaiah scroll",
    "1qphab": "dead sea scrolls qumran habakkuk commentary pesher",
    "sinaiticus": "codex sinaiticus uncial greek",
    "alexandrinus": "codex alexandrinus uncial greek",
    "vaticanus": "codex vaticanus uncial greek",
    "aleppo": "aleppo codex masoretic keter",
    "nash": "nash papyrus decalogue shema"
  };

  function resolveWitnesses(ms, query) {
    var key = normTerm(query);
    if (!key || key.length < 3 || !ms || !ms.witnesses ||
        tooCommonToAnswer(key)) return [];
    var out = [];
    Object.keys(ms.witnesses).forEach(function (id) {
      var w = ms.witnesses[id];
      /* The name and the find-spot answer a single word -- "sinaiticus",
         "aleppo", "qumran" are each one. The alias phrases only answer a
         phrase: "dead" is a word in "dead sea scrolls" and is not a
         question about a manuscript, while "dead sea scrolls" is nothing
         else. */
      var named = " " + normTerm(w.name + " " + (w.found || "")) + " ";
      var also = " " + normTerm(WITNESS_WORDS[id] || "") + " ";
      var hit = named.indexOf(" " + key + " ") !== -1 ||
                (key.indexOf(" ") !== -1 && also.indexOf(key) !== -1);
      if (!hit) return;
      // Somewhere to go: the first work this witness attests, whose page
      // carries the witness box that describes it.
      var where = null;
      Object.keys(ms.works || {}).some(function (wid) {
        if ((ms.works[wid] || []).indexOf(id) === -1) return false;
        where = wid;
        return true;
      });
      if (where) out.push({ id: id, witness: w, workId: where });
    });
    return out.slice(0, 3);
  }


  function resolveTraditions(table, query) {
    var key = normTerm(query);
    if (!key || key.length < 3 || !table || tooCommonToAnswer(key)) return [];
    var out = [];
    table.traditions.forEach(function (t) {
      if (out.length >= 3) return;
      var words = [normTerm(t.name)].concat(
        (t.also || []).map(function (a) { return normTerm(a); }));
      var hit = words.some(function (w) {
        var bare = w.replace(/^the /, "");
        // The whole name, or the whole name less a leading "the", so
        // "catholic church" and "the catholic church" are one question.
        if (w === key || bare === key) return true;
        // A word of it, once the reader has typed enough of one to have
        // meant it: "baptist" out of "baptist churches".
        if (key.length > 4 && (" " + w + " ").indexOf(" " + key + " ") !== -1) {
          return true;
        }
        // And singular for plural, which is the commonest way of typing
        // one of these: "quaker" for Quakers, "copt" for Copts.
        return (" " + w + " ").indexOf(" " + key + "s ") !== -1;
      });
      if (hit) out.push(t);
    });
    return out;
  }

  /* What the answer says, which is a different sentence depending on
     whether the tradition has a canon here at all. */
  function sharedWith(table, t) {
    if (!t.canon || !table) return 0;
    var n = 0;
    table.traditions.forEach(function (o) {
      if (o.id !== t.id && o.canon === t.canon && !o.approx) n++;
    });
    return n;
  }

  function traditionSaid(table, t) {
    if (!t.canon) return t.note;
    var name = CANON_IN_FULL[t.canon] || t.canon;
    /* An approximate canon is never announced as the tradition's own. The
       Coptic and Armenian churches are Oriental Orthodox and this volume
       compares the Eastern column; saying "reads the Eastern Orthodox
       canon" and then taking it back in the next sentence is the lead
       asserting what the note denies. */
    if (t.approx) {
      return "Nearest column here: the " + name + " canon." +
             (t.note ? " " + t.note : "");
    }
    /* Said on every row that has nothing else to say, which is most of
       them, and which is the point rather than a gap: these names differ
       over a great deal and not over which books are in the Bible. */
    var also = sharedWith(table, t);
    var lead = "Reads the " + name + " canon" +
      (also ? ", as do " + fmt(also) + " other " +
              (also === 1 ? "tradition" : "traditions") + " listed here." : ".");
    return lead + (t.note ? " " + t.note : "");
  }

  var NAMED_PASSAGES = [
    { name: "The Sermon on the Mount", work: "matthew", ch: 5, to: 7 },
    { name: "The Beatitudes", work: "matthew", ch: 5, v: 3 },
    { name: "The Lord's Prayer", work: "matthew", ch: 6, v: 9 },
    { name: "The Ten Commandments", work: "exodus", ch: 20 },
    { name: "The Shema", work: "deuteronomy", ch: 6, v: 4 },
    { name: "The Golden Rule", work: "matthew", ch: 7, v: 12 },
    { name: "The Prodigal Son", work: "luke", ch: 15, v: 11 },
    { name: "The Good Samaritan", work: "luke", ch: 10, v: 25 },
    { name: "The Creation", work: "genesis", ch: 1 },
    { name: "The Garden of Eden", work: "genesis", ch: 2 },
    { name: "The Flood", work: "genesis", ch: 6 },
    { name: "The Tower of Babel", work: "genesis", ch: 11 },
    { name: "The Binding of Isaac", work: "genesis", ch: 22 },
    { name: "The Burning Bush", work: "exodus", ch: 3 },
    { name: "The Parting of the Sea", work: "exodus", ch: 14 },
    { name: "The Valley of Dry Bones", work: "ezekiel", ch: 37 },
    { name: "The Suffering Servant", work: "isaiah-40-55-second-isaiah", ch: 53 },
    { name: "The Love Chapter", work: "1-corinthians", ch: 13 },
    { name: "The Armour of God", work: "ephesians", ch: 6, v: 10 },
    { name: "The Faith Chapter", work: "hebrews", ch: 11 },
    { name: "The Magnificat", work: "luke", ch: 1, v: 46 },
    { name: "The Nativity", work: "luke", ch: 2 },
    { name: "The Last Supper", work: "luke", ch: 22, v: 14 },
    { name: "The Road to Emmaus", work: "luke", ch: 24, v: 13 },
    { name: "Pentecost", work: "acts", ch: 2 },
    { name: "The Fruit of the Spirit", work: "galatians", ch: 5, v: 22 },
    { name: "The Four Horsemen", work: "revelation", ch: 6 },
    { name: "The New Jerusalem", work: "revelation", ch: 21 }
  ];

  /* The passage names are answered by the same machinery a reference is:
     the chapter number is printed on the chapter's own label, so which work
     file carries "Chapter 53" is a question asked of the file rather than
     computed from an offset the Isaiah split would break. */
  function resolveNamedPassages(manifest, query) {
    var key = normTerm(query);
    if (!key || key.length < 3 || tooCommonToAnswer(key)) return [];
    var works = {};
    manifest.sections.forEach(function (s) {
      s.works.forEach(function (w) { works[w.id] = { work: w, section: s }; });
    });
    return NAMED_PASSAGES.filter(function (p) {
      var name = normTerm(p.name);
      // The name, with or without its "the" -- and a part of the name only
      // when the reader typed more than one word. "God" is a word in "the
      // armour of God" and is not a request for Ephesians 6.
      if (name === key || name.replace(/^the /, "") === key) return true;
      return key.indexOf(" ") !== -1 &&
             (" " + name + " ").indexOf(" " + key + " ") !== -1;
    }).map(function (p) {
      var m = works[p.work];
      if (!m) return null;
      return { name: p.name, work: m.work, section: m.section,
               chapter: p.ch, verse: p.v || null, to: p.to || null };
    }).filter(Boolean).slice(0, 4);
  }

  function viewSearch(manifest, initialQuery, initialScope) {
    var wrap = el("div", { class: "wrap" });
    wrap.appendChild(el("h1", { text: "Search" }));
    wrap.appendChild(el("p", {
      class: "lede",
      text: "Every word of every text, including the deuterocanon, 1 Enoch, " +
            "Jubilees and the Apostolic Fathers — or only one book, only the " +
            "books one tradition receives, or only the ones left out of every " +
            "canon. Wrap a phrase in quotes to " +
            "match it exactly, or type a reference — Psalm 23, Job 38:4 — to " +
            "go straight to it."
    }));

    var input = el("input", {
      type: "search", placeholder: 'Psalm 23, "a still small voice", or: watchers heaven',
      value: initialQuery || "", autocomplete: "off", spellcheck: "false"
    });

    var scopeSel = el("select", { "aria-label": "Which books to search" });
    scopeSel.appendChild(el("option", { value: "", text: "Every book" }));
    /* Grouped by era, because a flat list of a hundred and sixty-three is a
       list you scroll rather than one you read -- and because the grouping
       is the volume's own argument: the order here is the order of
       composition, so the heading a book sits under says when it was
       written. */
    manifest.sections.forEach(function (section) {
      var withText = section.works.filter(function (w) { return !!w.chapters; });
      if (!withText.length) return;
      var label = section.name || section.title || "";
      if (section.roman) label = section.roman + ". " + label;
      var group = el("optgroup", { label: titleCase(label) });
      withText.forEach(function (work) {
        group.appendChild(el("option", {
          value: work.id, text: titleCase(work.title)
        }));
      });
      scopeSel.appendChild(group);
    });

    /* A canon is a scope too, and it is told apart from a book by this
       prefix -- in the select and in the URL segment, which are the same
       string. No work id contains a colon: slugify() in tools/parse_book.py
       makes them out of [a-z0-9] and hyphens and can make nothing else. */
    var CANON_SCOPE = "canon:";
    /* And a collection is a scope by the same trick, under its own prefix.
       "Where do the Gospels say this" is the commonest narrowing there is
       and no canon can express it: a canon is every book a tradition
       receives, and the four Gospels are a division inside one. */
    var GROUP_SCOPE = "in:";
    var canonWorks = null;               // canon key -> { workId: 1 }
    var excerptWorks = {};               // chapters printed twice; see below
    var collections = null;              // slug -> { title, works: [ids] }

    function isCanonScope(s) {
      return String(s).lastIndexOf(CANON_SCOPE, 0) === 0;
    }
    function isGroupScope(s) {
      return String(s).lastIndexOf(GROUP_SCOPE, 0) === 0;
    }
    /* The two behave alike everywhere below -- neither is a work id, both
       arrive before canon.json does, both name a set rather than a book --
       so where the difference does not matter they are asked about together. */
    function isSetScope(s) {
      return isCanonScope(s) || isGroupScope(s);
    }

    var markCanon = store.get("mark-canon", "");

    /* The scope, held here rather than read off the select, because for a
       moment it is something the select cannot yet say: a link narrowed to a
       canon arrives before the file naming that canon's books does. */
    var scope = initialScope || "";
    scopeSel.value = scope;
    /* An id in the URL that names nothing this select offers -- a stale
       link, a mistyped slug -- is dropped rather than kept as a scope no
       verse can ever be in. A canon and a collection are the two things not
       offered yet, so they are kept until canon.json has had its chance
       below. */
    if (!scopeSel.value && !isSetScope(scope)) scope = "";

    /* Which works each tradition receives, from the file the Canons page
       draws -- so the two can never disagree about what is Catholic -- and
       asked for after the page is up, so a reader who never opens this
       select does not wait on it. */
    var canonReady = getJSON("canon.json").then(function (canon) {
      canonWorks = {};
      canon.canons.forEach(function (c) { canonWorks[c] = {}; });
      var held = {};
      canon.books.forEach(function (b) {
        Object.keys(b.canons).forEach(function (c) {
          if (!canonWorks[c]) return;
          // Present in that canon's column at all -- received, printed as an
          // appendix, or received in some branches -- which is the same rule
          // the Canons page filters by, and the same one a reader means by
          // "the books in my Bible".
          b.works.forEach(function (w) { canonWorks[c][w] = 1; held[w] = 1; });
        });
      });

      excerptWorks = canon.excerpts || {};
      canonWorks[CANON_NONE] = {};
      manifest.sections.forEach(function (section) {
        section.works.forEach(function (w) {
          if (!w.chapters || held[w.id] || excerptWorks[w.id]) return;
          canonWorks[CANON_NONE][w.id] = 1;
        });
      });

      var group = el("optgroup", { label: "By canon" });
      canon.canons.forEach(function (c) {
        group.appendChild(el("option", {
          value: CANON_SCOPE + c,
          text: "The " + (CANON_IN_FULL[c] || c) + " canon"
        }));
      });
      // Last, because it is what the five leave over.
      group.appendChild(el("option", {
        value: CANON_SCOPE + CANON_NONE,
        text: "The books left out of every canon"
      }));
      // Under every book and above the books themselves: the list runs from
      // the widest scope to the narrowest.
      scopeSel.insertBefore(group, scopeSel.children[1] || null);

      /* And the collections, between the canons and the single books,
         because that is where they sit by size. Only the divisions and the
         two testaments are offered here: this edition's own sections are
         already the optgroup headings further down the list, so listing
         them again as scopes would print every era's name twice. */
      collections = buildCollections(manifest, canon);
      var groups = el("optgroup", { label: "By collection" });
      collections.order.forEach(function (id) {
        var c = collections.table[id];
        if (c.kind === "section") return;
        groups.appendChild(el("option", {
          value: GROUP_SCOPE + id, text: c.title
        }));
      });
      if (groups.children.length) {
        scopeSel.insertBefore(groups, group.nextSibling);
      }

      /* And the sentence that says what the marking means, which is a
         sentence rather than a labelled control because the rule is short
         enough to read: "Mark verses not in the Protestant canon". */
      markSel.appendChild(el("option", { value: "", text: "any canon" }));
      canon.canons.forEach(function (c) {
        markSel.appendChild(el("option", {
          value: c, text: "the " + (CANON_IN_FULL[c] || c) + " canon"
        }));
      });
      // A key from an older build, or from another tab's future one, is not
      // a canon this file knows: fall back rather than measure against a set
      // that does not exist.
      markSel.value = markCanon;
      if (!markSel.value) markCanon = "";
      markRow.hidden = false;

      if (isSetScope(scope)) {
        scopeSel.value = scope;              // now that the option exists
        if (!scopeSel.value) scope = "";     // a key nothing here knows
      }
    }).catch(function () {
      /* No list, no canon entries. An option that would quietly search the
         whole library under a tradition's name is worse than not offering
         the tradition at all. The collections built off the same file go
         with it, for the same reason: "the Gospels" over results from
         outside them is the same lie in a smaller hat. */
      canonWorks = {};
      collections = null;
    });

    function scopeReady(want) {
      return canonReady.then(function () {
        var keep = null;
        if (want && !isSetScope(want)) {
          keep = function (w) { return w === want; };
        } else if (isCanonScope(want)) {
          var set = canonWorks && canonWorks[want.slice(CANON_SCOPE.length)];
          if (set) keep = function (w) { return !!set[w]; };
        } else if (isGroupScope(want)) {
          var c = collections &&
                  own(collections.table, want.slice(GROUP_SCOPE.length));
          if (c) {
            var member = {};
            c.works.forEach(function (w) { member[w] = 1; });
            keep = function (w) { return !!member[w]; };
          }
        }
        var mine = canonWorks && canonWorks[markCanon || CANON_NONE];
        return {
          keep: keep,
          mark: function (w) {
            if (!mine || excerptWorks[w]) return false;
            return markCanon ? !mine[w] : !!mine[w];
          }
        };
      });
    }

    /* What the mark says: the same canon the control names, said about one
       verse instead of about the search. */
    function markLabel() {
      return markCanon
        ? "outside the " + (CANON_IN_FULL[markCanon] || markCanon) + " canon"
        : "outside every canon";
    }

    /* How a scope is named back to the reader: a book by its title, a canon
       by the tradition's name. Read from the data rather than from the
       select, which is a moment behind it. */
    function scopeTitle(want) {
      if (isCanonScope(want)) {
        var key = want.slice(CANON_SCOPE.length);
        if (key === CANON_NONE) return CANON_NONE_TITLE;
        return "the " + (CANON_IN_FULL[key] || key) + " canon";
      }
      if (isGroupScope(want)) {
        var c = collections &&
                own(collections.table, want.slice(GROUP_SCOPE.length));
        return c ? c.title : want.slice(GROUP_SCOPE.length);
      }
      var title = want;
      manifest.sections.forEach(function (s) {
        s.works.forEach(function (w) {
          if (w.id === want) title = titleCase(w.title);
        });
      });
      return title;
    }

    /* Nothing found, said as a fact about what was searched. A reader who
       narrowed to Psalms has not learnt that the word is absent from the
       volume, and must not be told that it is. */
    function nothingMatched(want) {
      if (!want) return "No verse matched.";
      return "No verse in " +
             (isSetScope(want) ? scopeTitle(want) : "that book") + " matched.";
    }

    wrap.appendChild(el("div", { class: "toolbar search-bar" }, [input, scopeSel]));

    /* Hidden until canon.json fills it: a select with nothing in it is a
       control that cannot answer the question it asks. */
    var markSel = el("select", { "aria-label": "Mark verses not in this canon" });
    markSel.addEventListener("change", function () {
      markCanon = markSel.value;
      store.set("mark-canon", markCanon);
      go();
    });
    var markRow = el("p", { class: "marking", hidden: true },
                     ["Mark verses not in ", markSel]);
    wrap.appendChild(markRow);

    var chips = el("div", { class: "chips" });
    ["\"living creatures\"", "watchers", "\"son of man\"", "jubilee", "resurrection", "wisdom"]
      .forEach(function (q) {
        chips.appendChild(el("a", {
          class: "chip", href: "#/search/" + encodeURIComponent(q), text: q.replace(/"/g, "")
        }));
      });
    wrap.appendChild(chips);

    var jump = el("div", { class: "jump" });
    var status = el("div", { class: "muted" });
    var bar = el("div", { class: "progress" }, [el("i")]);
    var results = el("div", { class: "results" });
    wrap.appendChild(jump);
    wrap.appendChild(status);
    wrap.appendChild(bar);
    wrap.appendChild(results);

    var runId = 0;

    var gaSearchTimer;
    function run(query, scope) {
      var mine = ++runId;
      try {
        clearTimeout(gaSearchTimer);
        var gaTerm = String(query || "").trim();
        if (window.location.hostname === "thebookandme.com" && typeof window.gtag === "function" &&
            gaTerm.length >= 3 && gaTerm.indexOf("@") === -1) {
          gaSearchTimer = setTimeout(function () {
            try {
              if (window.bookLastSearch === gaTerm) return;
              window.bookLastSearch = gaTerm;
              window.gtag("event", "site_search", { search_term: gaTerm.slice(0, 100) });
            } catch (_) { /* search works without counting */ }
          }, 1000);
        }
      } catch (_) { /* search works without counting */ }
      /* Remembered here rather than in the input handler, because a search
         reached by its URL -- a shared link, a bookmark, the back button --
         never touches the input handler and is just as much a search. */
      rememberSearch(query);
      results.innerHTML = "";
      jump.innerHTML = "";
      bar.firstChild.style.width = "0%";

      var hasReferenceHit = false;
      var emptyTextStatus = false;
      var slots = {};
      ["reference", "passage", "collection", "tradition", "thread", "entry",
       "witness", "page"].forEach(function (k) {
        slots[k] = el("div");
        jump.appendChild(slots[k]);
      });

      /* Each box says which question it is answering, in a class as well as
         in its heading: a page can carry five of them at once, and "the
         first jump link" stops meaning anything the moment it can be a
         dictionary entry as easily as a reference. */
      function answerBox(slot, head, rows) {
        if (mine !== runId || !rows.length) return;
        var box = el("div", { class: "jump-box is-" + slot });
        box.appendChild(el("p", { class: "jump-head", text: head }));
        rows.forEach(function (r) { box.appendChild(r); });
        slots[slot].appendChild(box);
      }

      /* A reference is a coordinate: the oldest of these answers and still
         the first, because somebody who typed one has told you exactly what
         they want. */
      locateReference(resolveReference(manifest, query)).then(function (places) {
        if (mine !== runId || !places.length) return;
        hasReferenceHit = true;
        if (emptyTextStatus) status.textContent = "";
        var box = el("div", { class: "jump-box is-reference" });
        box.appendChild(el("p", { class: "jump-head", text: places.length === 1
          ? "That is a place in the volume:" : "That could be any of these:" }));
        places.slice(0, 6).forEach(function (r) {
          var where = titleCase(r.title) + (r.label ? " · " + r.label : "");
          box.appendChild(el("a", {
            class: "jump-link",
            href: "#/read/" + r.workId + "/" + r.idx + (r.verse ? "/v" + r.verse : "")
          }, [
            el("span", { class: "jump-where", text: where +
              (r.verse ? ":" + r.verse : "") }),
            el("span", { class: "jump-era", text: r.section.name || r.section.title || "" })
          ]));
          /* One work here is printed under a title that names a different and
             much more famous text, so "gospel of thomas" resolved to a single
             confident answer -- the Infancy Gospel -- under a heading saying
             that is a place in the volume, with nothing correcting it. The
             correction travels with the work: see tools/build_cautions.py. */
          if (r.caution) {
            box.appendChild(el("p", { class: "jump-caution", text: r.caution }));
          }
        });
        slots.reference.appendChild(box);
      });

      /* A passage by the name it is known under rather than by its
         coordinate, which is how almost everybody holds one. */
      locateReference(resolveNamedPassages(manifest, query)).then(function (found) {
        answerBox("passage", found.length === 1
          ? "That passage is here:" : "Those passages are here:",
          found.slice(0, 4).map(function (r) {
            return el("a", {
              class: "jump-link",
              href: "#/read/" + r.workId + "/" + r.idx +
                    (r.verse ? "/v" + r.verse : "")
            }, [
              el("span", { class: "jump-where", text: r.name }),
              el("span", { class: "jump-era", text: titleCase(r.title) +
                (r.label ? " · " + r.label : "") })
            ]);
          }));
      });

      /* A collection: the answer to "new testament", which is the query
         this whole layer was built for. Waits on canon.json, because half
         of these are read off it. */
      canonReady.then(function () {
        var found = resolveCollections(collections, query);
        answerBox("collection", found.length === 1
          ? "That is a collection in the volume:"
          : "Those are collections in the volume:",
          found.map(function (c) {
            return el("a", { class: "jump-link", href: "#/collection/" + c.id }, [
              el("span", { class: "jump-where", text: c.title }),
              el("span", { class: "jump-era", text: c.works.length +
                (c.works.length === 1 ? " work" : " works") })
            ]);
          }));
      }).catch(function () {});

      /* The name a reader has for their own Bible. Offered under the
         collection it usually resolves to, because "Baptist" is a question
         about which books, and the answer is a set of them. */
      getJSON("traditions.json").then(function (table) {
        var found = resolveTraditions(table, query);
        if (!found.length) return;
        var rows = [];
        found.forEach(function (t) {
          /* A canon means somewhere to go: that canon's books, scoped and
             ready for the next word the reader types. Without one there is
             no honest destination, so the row is not a link -- a row that
             looks like a link and lands on the nearest column would be the
             exact error the note is there to prevent. */
          var head = t.canon
            ? el("a", { class: "jump-link",
                        href: "#/search//" + CANON_SCOPE + t.canon }, [
                el("span", { class: "jump-where", text: t.name }),
                el("span", { class: "jump-era", text: (t.approx ? "nearest: the " : "the ") +
                  (CANON_IN_FULL[t.canon] || t.canon) + " canon" })
              ])
            : el("div", { class: "jump-link is-unplaced" }, [
                el("span", { class: "jump-where", text: t.name }),
                el("span", { class: "jump-era", text: "not one of the five" })
              ]);
          rows.push(head);
          var said = traditionSaid(table, t);
          if (said) rows.push(el("p", { class: "jump-said", text: said }));
        });
        answerBox("tradition", found.length === 1
          ? "Which books that tradition reads:"
          : "Which books those traditions read:", rows);
      }).catch(function () {});

      /* A thread. "Where do the dead go" is the exact title of one and
         answered with fourteen verses containing the word "dead". */
      getJSON("threads.json").then(function (threads) {
        answerBox("thread", "The library argues about that:",
          resolveThreads(threads, query).map(function (t) {
            return el("a", { class: "jump-link", href: "#/thread/" + t.id }, [
              el("span", { class: "jump-where", text: t.title }),
              el("span", { class: "jump-era", text: (t.stops || []).length +
                " passages" })
            ]);
          }));
      }).catch(function () {});

      /* The dictionary and the gazetteer, which between them know who
         Abaddon was and where Bethlehem is, and could be asked only by
         tapping the word on a page you had already found. */
      lookup(query).then(function (found) {
        if (!found) return;
        var name = found.entry ? found.entry.name
                 : (found.place ? found.place.name : query);
        var what = found.entry && found.place ? "A person, and a place"
                 : (found.place ? "A place" : "In the dictionary");
        var row = el("a", {
          class: "jump-link", href: "#/search/" + encodeURIComponent(query),
          onclick: function (e) {
            // Not a navigation: the definition is a sheet over this page,
            // and the href is there so the row is a real link for a
            // keyboard and a screen reader.
            e.preventDefault();
            showEntry(name, found);
          }
        }, [
          el("span", { class: "jump-where", text: name }),
          el("span", { class: "jump-era", text: what })
        ]);
        answerBox("entry", "There is an entry for that:", [row]);
      }).catch(function () {});

      /* The manuscripts. "Dead sea scrolls" is not the name of any of them
         and is what two of them are. */
      getJSON("manuscripts.json").then(function (ms) {
        answerBox("witness", "A manuscript witness:",
          resolveWitnesses(ms, query).map(function (w) {
            return el("a", {
              class: "jump-link", href: "#/read/" + w.workId + "/0"
            }, [
              el("span", { class: "jump-where", text: w.witness.name }),
              el("span", { class: "jump-era", text: w.witness.date || "" })
            ]);
          }));
      }).catch(function () {});

      /* And the site's own pages, which a reader looks for in the search
         box because that is where you look for things. */
      answerBox("page", "A page here:",
        resolveSitePages(query).map(function (p) {
          return el("a", { class: "jump-link", href: p.href }, [
            el("span", { class: "jump-where", text: p.title }),
            el("span", { class: "jump-era", text: p.note })
          ]);
        }));

      var phrase = null;
      var m = query.match(/^\s*"(.+)"\s*$/);
      // Folded, because the verses it will be compared against are folded:
      // a phrase typed as "Caesar's household" has to meet "Cæsar's" on the
      // page, and the index has already filed that chapter under "caesar".
      if (m) phrase = fold(m[1]).replace(/\s+/g, " ").trim();

      var terms = tokenise(phrase || query);
      if (!terms.length) { status.textContent = ""; return; }

      status.textContent = "Looking up terms…";

      var index = getJSON("chapters.json").then(function (tbl) {
        var shards = {};
        terms.forEach(function (t) {
          var k = /^[a-z]/.test(t) ? t[0] : "0";
          shards[k] = true;
        });
        return Promise.all(Object.keys(shards).map(function (k) {
          return getJSON("index/" + k + ".json").catch(function () { return {}; });
        })).then(function (loaded) {
          var lookup = {};
          Object.keys(shards).forEach(function (k, i) { lookup[k] = loaded[i]; });
          return { tbl: tbl, lookup: lookup };
        });
      });

      Promise.all([scopeReady(scope), index]).then(function (both) {
        if (mine !== runId) return;
        var keep = both[0].keep, mark = both[0].mark, ctx = both[1];
        /* The canon list never arrived, so the scope cannot be honoured.
           Searching everything and saying so is better than printing a
           tradition's name over results from outside it. */
        if (isSetScope(scope) && !keep) scope = "";
        var tbl = ctx.tbl, lookup = ctx.lookup;

        // Narrow to candidate chapters using the selective terms only.
        //
        // The narrowing has to use the same rule the verse test below uses,
        // and that rule is a prefix: "jubilee" is meant to find "jubilees",
        // and does, once the chapter is being read. The index files whole
        // words, so asking it for the exact token and then prefix-matching
        // inside whatever came back returns only the verses that happen to
        // sit beside the exact spelling. Searching for "caesar" found 44 of
        // the 59 verses that mention him: the other 15 say "Caesarea", which
        // is a token of its own and so never made it into the candidates.
        //
        // Every token in the shard that starts with the term contributes its
        // chapters instead. The largest shard holds about two thousand
        // tokens, so this is a scan of a few thousand strings once per term.
        var candidate = null;
        var unknown = [];
        terms.forEach(function (t) {
          var k = /^[a-z]/.test(t) ? t[0] : "0";
          var table = lookup[k];
          if (!table) { unknown.push(t); return; }

          var set = null, matched = false, common = false;
          for (var token in table) {
            if (token.lastIndexOf(t, 0) !== 0) continue;      // startsWith
            matched = true;
            if (table[token] === 0) { common = true; break; } // no narrowing
            if (set === null) set = {};
            var post = table[token];
            for (var i = 0; i < post.length; i++) set[post[i]] = 1;
          }

          if (!matched) { unknown.push(t); return; }
          if (common || set === null) return;   // too common to narrow with

          if (candidate === null) candidate = set;
          else {
            var next = {};
            Object.keys(candidate).forEach(function (c) { if (set[c]) next[c] = 1; });
            candidate = next;
          }
        });

        if (unknown.length) {
          emptyTextStatus = true;
          status.textContent = hasReferenceHit ? "" : "No text contains " +
            unknown.map(function (u) { return '"' + u + '"'; }).join(" or ") + ".";
          bar.firstChild.style.width = "100%";
          return;
        }

        var ids = candidate === null
          ? tbl.chapters.map(function (_, i) { return i; })
          : Object.keys(candidate).map(Number);

        if (!ids.length) {
          emptyTextStatus = true;
          status.textContent = hasReferenceHit ? "" : "No chapter contains all of those words.";
          bar.firstChild.style.width = "100%";
          return;
        }

        // Group candidate chapters by work so each work is fetched once.
        var byWork = {};
        ids.forEach(function (cid) {
          var row = tbl.chapters[cid];
          (byWork[row[0]] = byWork[row[0]] || []).push([cid, row[1]]);
        });

        var workIds = Object.keys(byWork);
        if (keep) workIds = workIds.filter(keep);
        if (!workIds.length) {
          bar.firstChild.style.width = "100%";
          emptyTextStatus = true;
          status.textContent = hasReferenceHit ? "" : nothingMatched(scope);
          return;
        }
        /* Counted over the works about to be read rather than over every
           candidate the index returned. The index knows nothing about the
           scope, so under one its count is the size of a search nobody
           asked for: "shepherd" in the Jewish canon said it was scanning
           124 chapters when 53 of them were in a book it would open. */
        var scanning = 0;
        workIds.forEach(function (w) { scanning += byWork[w].length; });
        status.textContent = "Scanning " + fmt(scanning) + " chapters in " +
                             fmt(workIds.length) +
                             (workIds.length === 1 ? " work…" : " works…");

        var flags = {}, flagged = 0;
        workIds.forEach(function (w) { if (mark(w)) { flags[w] = 1; flagged++; } });
        if (!flagged || flagged === workIds.length) flags = {};

        var found = 0, done = 0, LIMIT = 300;
        var order = {};
        manifest.sections.forEach(function (s, si) {
          s.works.forEach(function (w, wi) { order[w.id] = si * 1000 + wi; });
        });
        workIds.sort(function (a, b) { return (order[a] || 0) - (order[b] || 0); });

        function step(i) {
          if (mine !== runId) return;
          if (i >= workIds.length || found >= LIMIT) {
            bar.firstChild.style.width = "100%";
            var where = scope ? " in " + scopeTitle(scope) : "";
            if (!found) emptyTextStatus = true;
            status.textContent = found
              ? fmt(found) + (found >= LIMIT ? "+ matches (showing the first " + LIMIT + ")" : " matches") + where
              : (hasReferenceHit ? "" : nothingMatched(scope));
            return;
          }
          var wid = workIds[i];
          // One question per work rather than per verse: which canon holds a
          // book is a fact about the book.
          var uncanonical = !!flags[wid];
          getJSON("works/" + wid + ".json").then(function (work) {
            if (mine !== runId) return;
            byWork[wid].forEach(function (pair) {
              if (found >= LIMIT) return;
              var chapter = work.chapters[pair[1]];
              if (!chapter) return;
              var units = chapter.verses
                ? chapter.verses.map(function (v) { return { ref: v.v, t: versePlain(v) }; })
                : (chapter.paras || []).map(function (t, k) { return { ref: null, t: t, k: k }; });

              units.forEach(function (u) {
                if (found >= LIMIT) return;
                // The same fold the index was built with. Comparing the
                // raw text here would undo it: the index narrows to the
                // chapter that has "Cæsar" in it and this test then throws
                // every one of those verses away, so the search reports no
                // match for a word it just located.
                var low = fold(u.t).replace(/\s+/g, " ");
                var ok = phrase
                  ? low.indexOf(phrase) !== -1
                  : terms.every(function (t) { return new RegExp("\\b" + t, "i").test(low); });
                if (!ok) return;
                found++;
                results.appendChild(resultRow(tbl, pair[0], wid, pair[1], u,
                                             phrase, terms, uncanonical));
              });
            });
            done++;
            bar.firstChild.style.width = Math.round(done / workIds.length * 100) + "%";
            step(i + 1);
          }).catch(function () { step(i + 1); });
        }
        step(0);
      });
    }

    function resultRow(tbl, cid, wid, chIdx, unit, phrase, terms, uncanonical) {
      var row = tbl.chapters[cid];
      var href = "#/read/" + wid + "/" + chIdx + (unit.ref ? "/v" + unit.ref : "");
      var label = titleCase(row[3]) + " · " + row[2] + (unit.ref ? ":" + unit.ref : "");

      var quote = function (t) { return t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); };
      var finder = phrase
        ? new RegExp(quote(phrase), "i")
        : (terms.length ? new RegExp("\\b" + quote(terms[0]) + "\\w*", "i") : null);

      var text = unit.t;
      var WINDOW = 420;
      if (text.length > WINDOW) {
        var at = finder ? text.search(finder) : -1;
        var from = at > 160 ? at - 160 : 0;
        // Never leave a word cut in half at either edge.
        if (from) {
          var space = text.indexOf(" ", from);
          from = space === -1 ? from : space + 1;
        }
        var to = from + WINDOW;
        if (to < text.length) {
          var back = text.lastIndexOf(" ", to);
          to = back > from ? back : to;
        }
        text = (from ? "… " : "") + text.slice(from, to) +
               (to < unit.t.length ? " …" : "");
      }

      var html = esc(text);
      if (phrase) {
        html = html.replace(new RegExp("(" + quote(esc(phrase)) + ")", "gi"),
                            "<mark>$1</mark>");
      } else {
        terms.forEach(function (t) {
          html = html.replace(new RegExp("(\\b" + quote(esc(t)) + "\\w*)", "gi"),
                              "<mark>$1</mark>");
        });
      }

      var ref = el("div", { class: "result-ref" }, [
        el("a", { href: href, text: label })
      ]);
      if (uncanonical) {
        ref.appendChild(el("span", { class: "result-outside", text: markLabel() }));
      }

      return el("div", { class: "result" }, [
        ref,
        el("div", { class: "result-text", html: html })
      ]);
    }

    /* The scope is in the URL beside the query -- a work id, or "canon:" and
       a canon's key -- so a narrowed search can be kept, shared and come
       back to, which is most of what it is for. */
    function go() {
      var q = input.value;
      /* A scope with no query keeps its place with an empty segment, so
         that narrowing to the Gospels and then typing a word does not
         silently lose the narrowing on the way through the URL. */
      var target = "#/search";
      if (q.trim() || scope) target += "/" + encodeURIComponent(q.trim() ? q : "");
      if (scope) target += "/" + scope;
      if (location.hash !== target) history.replaceState(null, "", target);
      run(q, scope);
    }

    var timer;
    input.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(go, 220);
    });
    scopeSel.addEventListener("change", function () {
      scope = scopeSel.value;
      clearTimeout(timer);
      go();
    });

    setTimeout(function () { input.focus(); }, 30);
    if (initialQuery) run(initialQuery, scope);

    return wrap;
  }

  /* ================================================================
     CANONS
     ================================================================ */

  var CANON_LABEL = {
    tanakh: "Jewish", protestant: "Protestant", catholic: "Catholic",
    orthodox: "E. Orthodox", ethiopian: "Ethiopian"
  };

  /* The same five, unabbreviated. The labels above head a table whose
     columns have to fit a phone; these are read in sentences -- the search
     scope, and what the search says it searched -- where "E. Orthodox" is
     an abbreviation nobody asked for. */
  var CANON_IN_FULL = {
    tanakh: "Jewish", protestant: "Protestant", catholic: "Catholic",
    orthodox: "Eastern Orthodox", ethiopian: "Ethiopian"
  };

  var CANON_NONE = "none";
  var CANON_NONE_TITLE = "the books left out of every canon";

  function viewCanons(manifest, canon) {
    var wrap = el("div", { class: "wrap-wide" });
    wrap.appendChild(el("h1", { text: "Which books belong to whom" }));
    wrap.appendChild(el("p", {
      class: "lede",
      text: "There has never been one Bible. Five traditions draw the boundary in " +
            "five places, and the disagreements are older than any of the printed " +
            "editions. Every book below that this volume carries is linked to its text."
    }));

    var cards = el("div", { class: "stats" });
    canon.canons.forEach(function (c) {
      var cov = canon.coverage[c];
      cards.appendChild(el("div", { class: "stat" }, [
        el("b", { text: cov.traditionalCount ? String(cov.traditionalCount) : "varies",
                  style: cov.traditionalCount ? null : "font-size:1.15rem;color:var(--ink-soft)" }),
        el("span", { text: CANON_LABEL[c] + " · " + cov.presentInVolume + " of " +
                           cov.units + " units here" })
      ]));
    });
    wrap.appendChild(cards);

    var notes = el("div", { class: "callout" });
    canon.canons.forEach(function (c) {
      notes.appendChild(el("p", { html: "<strong>" + CANON_LABEL[c] + ".</strong> " +
                                        esc(canon.coverage[c].caveat) }));
    });
    wrap.appendChild(notes);

    var filter = "all";
    var tableBox = el("div");

    var chips = el("div", { class: "chips" });
    [["all", "All books"]].concat(canon.canons.map(function (c) {
      return [c, "In the " + CANON_LABEL[c] + " canon"];
    })).forEach(function (p) {
      chips.appendChild(el("button", {
        class: "chip", "aria-pressed": filter === p[0] ? "true" : "false", text: p[1],
        onclick: function () {
          filter = p[0];
          Array.prototype.forEach.call(chips.children, function (b) {
            b.setAttribute("aria-pressed", b.textContent === p[1] ? "true" : "false");
          });
          render();
        }
      }));
    });
    wrap.appendChild(chips);
    wrap.appendChild(tableBox);

    var byId = {};
    manifest.sections.forEach(function (s) {
      s.works.forEach(function (w) { byId[w.id] = { w: w, s: s }; });
    });

    function cell(status) {
      if (status === "canon") return el("td", { class: "yes", text: "●", title: "Received as scripture" });
      if (status === "appendix") return el("td", { class: "part", text: "◐", title: "Printed, outside the canon" });
      if (status === "varies") return el("td", { class: "part", text: "◐", title: "In some branches only" });
      return el("td", { class: "no", text: "·" });
    }

    function render() {
      tableBox.innerHTML = "";
      var table = el("table", { class: "grid" });
      table.appendChild(el("thead", {}, [el("tr", {}, [
        el("th", { text: "Book" })
      ].concat(canon.canons.map(function (c) {
        return el("th", { text: CANON_LABEL[c] });
      })).concat([
        el("th", { text: "Era here" }), el("th", { text: "Text" })
      ]))]));

      var tb = el("tbody");
      canon.books.forEach(function (b) {
        if (filter !== "all" && !b.canons[filter]) return;
        var eras = b.works.map(function (id) {
          return byId[id] ? (byId[id].s.roman || "＋") : null;
        }).filter(Boolean);

        var link = el("td");
        if (!b.present) {
          link.appendChild(el("span", { class: "muted", text: "not here" }));
        } else if (b.partialWhy) {
          b.works.forEach(function (id, i) {
            if (i) link.appendChild(document.createTextNode(" · "));
            link.appendChild(el("a", { href: "#/read/" + id + "/0", text: i === 0 && b.works.length === 1 ? "read the part here" : String(i + 1) }));
          });
        } else {
          b.works.forEach(function (id, i) {
            if (i) link.appendChild(document.createTextNode(" · "));
            link.appendChild(el("a", { href: "#/read/" + id + "/0", text: i === 0 && b.works.length === 1 ? "read" : String(i + 1) }));
          });
        }

        // Why a book is missing, or which part of it is here, has been in
        // canon.json since it was first written down and has never been on
        // the page. A table that says "not here" and nothing else is the
        // kind of unsourced editorial claim this volume refuses everywhere
        // else, and one that says "read" over half a book is worse.
        var why = b.present ? b.partialWhy : b.absentWhy;
        var whySource = b.present ? b.partialSource : b.absentSource;

        tb.appendChild(el("tr", {}, [
          el("td", {}, [
            el("strong", { text: b.name }),
            b.foldedInto ? el("div", { class: "tiny", text: "counted inside " + b.foldedInto }) : null,
            why ? el("details", { class: "tiny why" }, [
              el("summary", { text: b.present ? "here in part — what is and is not" : "why it is not here" }),
              el("p", { text: why }),
              whySource ? el("p", { class: "muted", text: whySource }) : null
            ]) : null
          ])
        ].concat(canon.canons.map(function (c) {
          return cell(b.canons[c]);
        })).concat([
          el("td", { class: "muted", text: eras.length ? eras.join(", ") : "—" }),
          link
        ])));
      });
      table.appendChild(tb);
      tableBox.appendChild(scroller(table, "Canon comparison, scrollable sideways"));
      tableBox.appendChild(el("p", { class: "tiny", text:
        "● received as scripture   ◐ printed but outside the canon, or received in some branches only   · absent" }));
    }

    render();
    return wrap;
  }

  /* ================================================================
     ACCURACY
     ================================================================ */


  function viewCollection(manifest, canon, id) {
    var wrap = el("div", { class: "wrap" });
    var built = buildCollections(manifest, canon);
    var c = own(built.table, id);

    if (!c) {
      wrap.appendChild(el("h1", { text: "No such collection" }));
      wrap.appendChild(el("p", { class: "lede", text:
        "Nothing here is filed under “" + id + "”. The contents list every " +
        "work in the volume, and the canons page lists the collections." }));
      wrap.appendChild(el("div", { class: "chips" }, [
        el("a", { class: "chip", href: "#/contents", text: "Contents" }),
        el("a", { class: "chip", href: "#/canons", text: "Which books belong to whom" }),
        el("a", { class: "chip", href: "#/search", text: "Search" })
      ]));
      return wrap;
    }

    wrap.appendChild(el("h1", { text: c.title }));
    if (c.note) wrap.appendChild(el("p", { class: "lede", text: c.note }));

    var byId = {};
    manifest.sections.forEach(function (s) {
      s.works.forEach(function (w) { byId[w.id] = { w: w, s: s }; });
    });

    /* What the collection costs to read, which is the question anybody
       standing in front of one is actually asking. */
    var chapters = 0, words = 0;
    c.works.forEach(function (id) {
      var m = byId[id];
      if (!m) return;
      chapters += m.w.chapters || 0;
      words += m.w.words || 0;
    });
    wrap.appendChild(el("p", { class: "muted", text:
      fmt(c.works.length) + (c.works.length === 1 ? " work · " : " works · ") +
      fmt(chapters) + " chapters · " + fmt(words) + " words" }));

    wrap.appendChild(el("div", { class: "chips" }, [
      el("a", { class: "chip primary",
                href: "#/search//in:" + c.id,
                text: "Search only these" }),
      el("a", { class: "chip", href: "#/contents", text: "Everything in the volume" }),
      el("a", { class: "chip", href: "#/canons", text: "Which books belong to whom" })
    ]));

    /* In the volume's order, not the collection's. A reader who has come
       here from "the gospels" is being shown, without being told, that Mark
       was written first: that is this edition's whole argument and the one
       thing a page like this must not quietly undo by printing Matthew at
       the top because a printed Bible does. */
    var order = {};
    manifest.sections.forEach(function (s, si) {
      s.works.forEach(function (w, wi) { order[w.id] = si * 1000 + wi; });
    });
    var works = c.works.filter(function (id) { return !!byId[id]; })
                       .sort(function (a, b) { return order[a] - order[b]; });

    var table = el("table", { class: "grid" });
    table.appendChild(el("thead", {}, [el("tr", {}, [
      el("th", { text: "Work" }),
      el("th", { text: "Written" }),
      el("th", { class: "num", text: "Chapters" }),
      el("th", { class: "num", text: "Words" })
    ])]));
    var tb = el("tbody");
    var byOwn = 0;
    works.forEach(function (id) {
      var m = byId[id];
      var own = m.w.positions && m.w.positions.span && m.w.positions.span.crit;
      var when;
      if (own) {
        when = el("td", { class: "muted", text: spanText(own) });
        byOwn++;
      } else {
        when = el("td", { class: "muted is-era", title: PLACED.section,
                          text: m.s.dates || "—" });
      }
      tb.appendChild(el("tr", {}, [
        el("td", {}, [el("a", { href: "#/read/" + id + "/0",
                                text: titleCase(m.w.title) })]),
        when,
        el("td", { class: "num", text: m.w.chapters || "—" }),
        el("td", { class: "num", text: m.w.words ? fmt(m.w.words) : "—" })
      ]));
    });
    table.appendChild(tb);
    wrap.appendChild(scroller(table, c.title + ", scrollable sideways"));

    /* Counted rather than left to be noticed, which is what the timeline
       does with the same two kinds of date and for the same reason. */
    if (works.length) {
      /* Three sentences rather than one with holes in it. "4 of these 4 ...
         the rest carry the era" describes a remainder that is not there, and
         "0 of these 27" opens on a number that says nothing. Hermas is the
         second case for all twenty-seven of its parts, and the Gospels the
         first for all four. */
      var cited = "each with its citation on the work itself";
      var looser = ", which is a looser claim";
      var said;
      if (!byOwn) {
        said = "None of these " + fmt(works.length) + " has a dated position " +
               "of its own. Each carries the era it is filed under" +
               looser + ". ";
      } else if (byOwn === works.length) {
        said = (works.length === 1 ? "This one is" : "All " +
                fmt(works.length) + " are") +
               " dated by the work's own position record, " + cited + ". ";
      } else {
        said = "<strong>" + fmt(byOwn) + "</strong> of these " +
               fmt(works.length) + " are dated by the work's own position " +
               "record, " + cited + ". The rest carry the era they are " +
               "filed under" + looser + ". ";
      }
      wrap.appendChild(el("p", { class: "muted dating-note", html: said +
        "<a href=\"#/method\">How the dating was decided</a>." }));
    }

    return wrap;
  }

  function viewAccuracy(findings, removals, splices) {
    var wrap = el("div", { class: "wrap" });
    wrap.appendChild(el("h1", { text: "Accuracy report" }));
    wrap.appendChild(el("p", { class: "lede", text: findings.summary }));
    wrap.appendChild(el("p", { class: "muted", text:
      "Every chapter and verse count below was checked against independent " +
      "reference figures rather than against the source file's own claims. " +
      "Where the source and the reference disagreed, the disagreement is listed." }));

    findings.groups.forEach(function (g) {
      wrap.appendChild(el("hr", { class: "rule" }));
      wrap.appendChild(el("div", { class: "group-head" }, [el("h2", { text: g.title })]));
      wrap.appendChild(el("p", { class: "muted", text: g.blurb }));
      g.items.forEach(function (it) {
        wrap.appendChild(el("div", { class: "finding" }, [
          el("h3", {}, [
            el("span", { class: "badge " + it.status, text: it.status }),
            document.createTextNode(it.claim)
          ]),
          el("p", { text: it.detail })
        ]));
      });
    });

    wrap.appendChild(el("hr", { class: "rule" }));
    wrap.appendChild(el("h2", { text: "Removal log" }));
    wrap.appendChild(el("p", { class: "muted", text:
      "Material deleted from the text as it was published, itemised. Nothing " +
      "was removed without being recorded here." }));

    var table = el("table", { class: "grid" });
    table.appendChild(el("thead", {}, [el("tr", {}, [
      el("th", { text: "Where" }), el("th", { text: "What" }),
      el("th", { text: "Chars" }), el("th", { text: "Opening words" })
    ])]));
    var tb = el("tbody");
    removals.forEach(function (r) {
      tb.appendChild(el("tr", {}, [
        el("td", { text: titleCase(r.where) }),
        el("td", { class: "muted", text: r.reason }),
        el("td", { text: fmt(r.chars) }),
        el("td", { class: "tiny", text: r.excerpt.slice(0, 90) + "…" })
      ]));
    });
    table.appendChild(tb);
    wrap.appendChild(scroller(table, "Findings, scrollable sideways"));

    if (splices && splices.length) {
      wrap.appendChild(el("hr", { class: "rule" }));
      wrap.appendChild(el("h2", { text: "Chapter boundaries repaired" }));
      wrap.appendChild(el("p", { class: "muted", text:
        "The Ante-Nicene Fathers print a heading above each chapter. Preparing " +
        "the source turned those headings into chapter markers, except where " +
        "the scan had misread the full stop as a comma — “CHAP, IV.—” rather " +
        "than “CHAP. IV.—”. Those headings stayed in the running text, the " +
        "chapters they opened were folded into the chapter before, and the " +
        "heading itself was read out as though it were scripture. The " +
        "boundaries below are put back by the parser, and the heading dropped, " +
        "as it is in every other chapter of these works." }));

      var stable = el("table", { class: "grid" });
      stable.appendChild(el("thead", {}, [el("tr", {}, [
        el("th", { text: "As printed" }), el("th", { text: "Chapter restored" }),
        el("th", { text: "Heading removed" })
      ])]));
      var sb = el("tbody");
      splices.forEach(function (sp) {
        sb.appendChild(el("tr", {}, [
          el("td", { class: "tiny", text: "CHAP. " + sp.numeral + ".—" }),
          el("td", { text: String(sp.chapter) }),
          el("td", { class: "muted", text: sp.heading })
        ]));
      });
      stable.appendChild(sb);
      wrap.appendChild(scroller(stable, "Table, scrollable sideways"));
    }

    wrap.appendChild(el("hr", { class: "rule" }));
    wrap.appendChild(el("h2", { text: "How the order was decided" }));
    wrap.appendChild(el("p", { html:
      "This page is about the text. The arrangement is a separate set of " +
      "decisions, and they are written down too: " +
      "<a href=\"#/method\">how the dating was decided</a> — what the two " +
      "columns on every work are, where each date comes from, how the bars " +
      "on a date card are derived, and the two things they cannot tell you." }));

    wrap.appendChild(el("hr", { class: "rule" }));
    wrap.appendChild(el("h2", { text: "How to check this yourself" }));
    wrap.appendChild(el("p", { html:
      "The parser, the audit and the index builder are in <code>tools/</code> " +
      "in the repository, and the original text is in <code>source/</code>. " +
      "Running <code>python3 tools/audit.py</code> checks the chapter and " +
      "verse counts and fails if a finding is not already written down. It " +
      "does not generate this page. The numbers in the sentences above are " +
      "held to the library by <code>tests/python/test_findings.py</code>, " +
      "which fails when a count here drifts from the data." }));

    return wrap;
  }

  /* ================================================================
     THREADS -- one question, traced across the collection
     ================================================================ */


  /* Where a bar comes from, in the reader's terms. A work with a position
     record of its own is placed by it; the rest are placed by the era they
     are filed under, which is a looser claim and is drawn as one. */
  var PLACED = {
    own: "from this work's own dated position",
    section: "from the era it is filed under, no dated position of its own"
  };

  function timelineRows(manifest, mode) {
    var rows = [];
    manifest.sections.forEach(function (s) {
      s.works.forEach(function (w) {
        var own = w.positions && w.positions.span && w.positions.span[mode];
        var sp = own || s.span || null;
        rows.push({
          id: w.id, title: w.title, section: s, span: sp,
          placed: own ? "own" : (s.span ? "section" : null),
          composite: (w.positions && w.positions.composite) || null,
          words: w.words
        });
      });
    });
    return rows;
  }

  function viewTimeline(manifest) {
    var wrap = el("div", { class: "wrap-wide" });
    wrap.appendChild(el("h1", { text: "The library on one axis" }));
    wrap.appendChild(el("p", { class: "lede", text:
      "Every work in the volume, drawn against time. A bar is a range, not a " +
      "date: its length is how much the position it comes from actually " +
      "commits to." }));

    var mode = store.get("timeline-mode", "crit");
    var body = el("div");

    var seg = el("div", { class: "seg" });
    [["crit", "Critical dating"], ["trad", "Traditional dating"]].forEach(function (p) {
      seg.appendChild(el("button", {
        "aria-pressed": mode === p[0] ? "true" : "false",
        text: p[1],
        onclick: function () {
          mode = p[0];
          store.set("timeline-mode", mode);
          Array.prototype.forEach.call(seg.children, function (b) {
            b.setAttribute("aria-pressed",
                           b.textContent === p[1] ? "true" : "false");
          });
          announce(p[1] + ": the order is redrawn");
          render();
        }
      }));
    });
    wrap.appendChild(el("div", { class: "toolbar" }, [seg]));
    wrap.appendChild(body);

    function render() {
      body.innerHTML = "";
      var rows = timelineRows(manifest, mode);
      var dated = rows.filter(function (r) { return r.span; });
      var undated = rows.filter(function (r) { return !r.span; });

      if (!dated.length) {
        body.appendChild(el("p", { class: "empty", text:
          "No work in the volume carries a date under this column." }));
        return;
      }

      /* Sorted by where the bar starts, so switching the column really does
         reorder the library rather than recolouring it. */
      dated.sort(function (a, b) {
        return a.span.frm - b.span.frm || a.span.to - b.span.to;
      });

      var lo = Math.min.apply(null, dated.map(function (r) { return r.span.frm; }));
      var hi = Math.max.apply(null, dated.map(function (r) { return r.span.to; }));
      var pad = Math.round((hi - lo) * 0.03) || 25;
      lo -= pad; hi += pad;
      var at = function (y) { return ((y - lo) / (hi - lo)) * 100; };

      /* A ruler the eye can hold: round centuries, thinned so the labels
         never collide on a phone. */
      var axis = el("div", { class: "tl-axis" });
      var step = (hi - lo) > 1600 ? 400 : (hi - lo) > 700 ? 200 : 100;
      var first = Math.ceil(lo / step) * step;
      for (var y = first; y <= hi; y += step) {
        /* There is no year zero: the tick that lands there is the boundary
           between the eras, not a date, and saying "0 CE" would be wrong. */
        var tick = el("span", { class: "tl-tick",
                                text: y === 0 ? "BCE | CE" : yearText(y) });
        tick.style.left = at(y) + "%";
        axis.appendChild(tick);
      }
      body.appendChild(axis);

      var list = el("div", { class: "tl-rows" });
      dated.forEach(function (r) {
        var row = el("a", {
          class: "tl-row placed-" + r.placed,
          href: "#/read/" + r.id + "/0"
        });
        row.appendChild(el("span", { class: "tl-name", text: titleCase(r.title) }));

        var track = el("span", { class: "tl-track" });
        var bar = el("span", {
          class: "tl-bar " + r.span.kind + (r.span.open ? " open-" + r.span.open : "") +
                 (r.composite ? " composite" : "")
        });
        var left = r.span.open === "before" ? 0 : at(r.span.frm);
        var right = r.span.open === "after" ? 100 : at(r.span.to);
        bar.style.left = left + "%";
        bar.style.width = Math.max(0.8, right - left) + "%";
        track.appendChild(bar);
        row.appendChild(track);

        row.appendChild(el("span", { class: "tl-when",
          text: spanText(r.span) + (r.composite ? " · not one date" : "") }));
        row.title = titleCase(r.title) + " — " + spanText(r.span) + "\n" +
                    PLACED[r.placed] +
                    (r.composite
                      ? "\nNot one date: the position for this work says " +
                        r.composite + "."
                      : "");
        list.appendChild(row);
      });
      body.appendChild(list);

      var byOwn = dated.filter(function (r) { return r.placed === "own"; }).length;
      body.appendChild(el("p", { class: "tl-note", html:
        "<strong>" + fmt(byOwn) + "</strong> of these " + fmt(dated.length) +
        " are placed by the work's own dated position, each with its citation " +
        "on the work itself. The rest are placed by the era they are filed " +
        "under, which is a looser claim, and are drawn fainter. " +
        "<a href=\"#/method\">How the dating was decided</a>." }));

      var layered = dated.filter(function (r) { return r.composite; });
      if (layered.length) {
        var note = el("details", { class: "tl-layered" });
        note.appendChild(el("summary", { text:
          fmt(layered.length) + " of these bars are not one date" }));
        note.appendChild(el("p", { class: "muted", text:
          "A bar is drawn from one position, and some of these books are not " +
          "one composition. Where a work's own critical position says so, the " +
          "bar is hatched rather than solid and the phrase is quoted below. " +
          "This volume keeps such books whole rather than splitting them, so " +
          "the hatching is the only warning the drawing can give." }));
        var list = el("ul", { class: "tl-layered-list" });
        layered.forEach(function (r) {
          list.appendChild(el("li", {}, [
            el("a", { href: "#/read/" + r.id + "/0", text: titleCase(r.title) }),
            el("span", { class: "muted", text: " — " + r.composite })
          ]));
        });
        note.appendChild(list);
        body.appendChild(note);
      }

      if (undated.length) {
        body.appendChild(el("details", { class: "tl-undated" }, [
          el("summary", { text: fmt(undated.length) +
            " works carry no date under this column" }),
          el("p", { class: "muted", text:
            "Nothing here is a gap in the data. Under the traditional column " +
            "many positions name a person rather than a time, and the later " +
            "collections — the Testaments, the Apostolic Fathers, the " +
            "Shepherd — are filed after the numbered eras and have no era " +
            "range to fall back on." }),
          el("div", { class: "tl-undated-list" }, undated.map(function (r) {
            return el("a", { class: "chip", href: "#/read/" + r.id + "/0",
                             text: titleCase(r.title) });
          }))
        ]));
      }
    }

    render();
    return wrap;
  }

  /* ================================================================
     METHOD -- how the order was decided, stated so it can be argued with
     ================================================================ */

  function viewMethod(manifest) {
    var wrap = el("div", { class: "wrap" });
    wrap.appendChild(el("h1", { text: "How the dating was decided" }));
    wrap.appendChild(el("p", { class: "lede", text:
      "This volume puts the texts in the order they were written. That order " +
      "is a series of decisions, and a reader who cannot see the decisions " +
      "has been handed a verdict. Here they are." }));

    function part(title, paras) {
      wrap.appendChild(el("hr", { class: "rule" }));
      wrap.appendChild(el("h2", { text: title }));
      paras.forEach(function (p) {
        wrap.appendChild(el("p", typeof p === "string" ? { text: p } : p));
      });
    }

    part("What the arrangement is, and is not", [
      "The arrangement follows the critical dating: the date a book reached " +
      "something like its present form, as argued from its language, the " +
      "events it knows about, and its relation to the books around it.",
      { html: "<strong>That is a decision about order, not a verdict about " +
        "truth.</strong> Every work carries the traditional position beside " +
        "the critical one, in the same size type, each with its citation. " +
        "Where they disagree the volume shows the disagreement rather than " +
        "resolving it. The order had to be <em>some</em> order; this one is " +
        "the one that makes the development of an idea visible, which is the " +
        "one thing this arrangement can do that a canonical Bible cannot." },
      "Nothing here is a claim to have settled a question scholars have not."
    ]);

    part("Where each date comes from", [
      "Neither column is quoted from a single authority, because no single " +
      "authority covers this range of texts. Each is a summary of the " +
      "majority position as it stands, written for this volume and " +
      "referenced so it can be checked: the traditional column cites the " +
      "text or the received attribution it rests on, and the critical column " +
      "cites the argument or the scholar the position is associated with.",
      { html: "A position with no citation is a build failure, not a warning. " +
        "<code>tools/audit.py</code> refuses to finish if any of the seven " +
        "fields on any of the " + fmt(52) + " position records is empty. " +
        "That rule exists because an editorial claim sitting beside verse " +
        "counts that were audited against independent references borrows " +
        "their authority without having earned it." }
    ]);

    part("How the bars are drawn", [
      "The positions are prose. The bars on each work's date card are read " +
      "out of that prose by a parser, and are arithmetic on what the position " +
      "already says — nothing is added.",
      { html: "Four forms are recognised. <strong>A year or a span of " +
        "years</strong> is taken as written. <strong>A century</strong> is " +
        "taken as its hundred years, so the 8th century BCE is 800–701 BCE. " +
        "<strong>A decade</strong> likewise. <strong>A named period</strong> " +
        "is the one case where boundaries are imposed that the position did " +
        "not state, so each is fixed by the event that fixes it, and a bar " +
        "drawn from one is hatched to mark it as the looser kind." },
      { html: "<strong>Where a position names a person rather than a time, " +
        "there is no bar and the card says so.</strong> “Samuel”, “Moses, " +
        "shortly before his death” — these are not dates, and drawing a " +
        "plausible-looking bar for them would be inventing evidence. About " +
        "two in five traditional positions have no bar for this reason. That " +
        "is a fact about the tradition, not a gap in the data." }
    ]);

    var table = el("table", { class: "grid" });
    table.appendChild(el("thead", {}, [el("tr", {}, [
      el("th", { text: "Period" }), el("th", { text: "Taken as" }),
      el("th", { text: "Fixed by" })
    ])]));
    var tb = el("tbody");
    (PERIOD_TABLE).forEach(function (row) {
      tb.appendChild(el("tr", {}, [
        el("td", { text: titleCase(row[0]) }), el("td", { text: row[1] }),
        el("td", { class: "muted", text: row[2] })
      ]));
    });
    table.appendChild(tb);
    wrap.appendChild(scroller(table, "Sources, scrollable sideways"));
    wrap.appendChild(el("p", { class: "muted", text:
      "Where a boundary is itself argued, the span is drawn wide rather than " +
      "picking a side." }));

    part("The two things the bars cannot tell you", [
      { html: "<strong>A composite book has one bar and several dates.</strong> " +
        "Genesis is not a book written between 500 and 400 BCE; it is a book " +
        "assembled then out of material centuries older. The bar shows when " +
        "the critical position puts the form we have, and the prose beside " +
        "it says the rest. Any single date for a composite work is a " +
        "simplification, and this one is no exception." },
      { html: "<strong>Overlapping bars are not agreement.</strong> They mean " +
        "the two positions admit a common date. Amos is dated the same way " +
        "by both columns and they still differ about whether the last five " +
        "verses are his." }
    ]);

    part("Seeing it", [
      { html: "<a href=\"#/timeline\">The library on one axis</a> draws every " +
        "work as a bar, under either column. Switching the column reorders " +
        "the whole library: under the traditional dating the Torah moves " +
        "eight hundred years and lands on top of everything else. A bar " +
        "placed by a work's own dated position is drawn solid; one placed by " +
        "the era it is filed under is drawn fainter, because it is a looser " +
        "claim." }
    ]);

    part("Arguing with it", [
      { html: "The source text is in <code>source/</code>, the positions in " +
        "<code>tools/positions.py</code>, the parser that reads the spans in " +
        "<code>tools/dates.py</code>, and the audit in " +
        "<code>tools/audit.py</code>. Every figure on this site can be " +
        "reproduced by running <code>./tools/build.sh</code>." },
      { html: "If a date here is wrong, the fix is a citation. Open an issue " +
        "with one and the position changes. That is the whole standard: " +
        "<a href=\"#/accuracy\">the accuracy report</a> lists what is known " +
        "to be imperfect, and this page lists how the rest was decided." }
    ]);

    return wrap;
  }

  /* Kept beside the method page it documents, and mirrored from PERIODS in
     tools/dates.py -- if one changes the other has to. */
  var PERIOD_TABLE = [
    ["monarchic", "1020–586 BCE", "Saul to the fall of Jerusalem"],
    ["exilic", "597–538 BCE", "the first deportation to the edict of Cyrus"],
    ["post-exilic", "538–332 BCE", "the return under Cyrus to Alexander"],
    ["persian period", "539–332 BCE", "the fall of Babylon to Alexander"],
    ["hellenistic", "332–63 BCE", "Alexander to Pompey's capture of Jerusalem"],
    ["maccabean", "167–63 BCE", "the revolt to Pompey"],
    ["hasmonean", "140–63 BCE", "Simon's rule to Pompey"],
    ["second temple", "516 BCE – 70 CE", "the rebuilt temple to its destruction"],
    ["roman period", "63 BCE – 324 CE", "Pompey to Constantine"]
  ];

  /* "II to IX", or just "IX" for a thread that stays inside one era. */
  function threadSpan(t) {
    var sp = t.sections || {};
    if (!sp.earliest) return t.stops.length ? "one era" : "";
    return sp.earliest === sp.latest
      ? sp.earliest
      : sp.earliest + " to " + sp.latest;
  }

  function viewThreads(threads) {
    var wrap = el("div", { class: "wrap" });
    wrap.appendChild(el("h1", { text: "Threads" }));
    wrap.appendChild(el("p", {}, [
      el("a", { class: "chip", href: "#/ask", text: "Ask your own question" }),
      " ",
      el("a", { class: "chip", href: "#/my-threads", text: "My saved Threads" })
    ]));
    wrap.appendChild(el("p", { class: "lede", text:
      "One question, followed across the whole collection in the order the " +
      "texts were written. This is the thing a chronological arrangement can " +
      "show and a normal Bible cannot: an idea being asked, answered, " +
      "contradicted and answered again over eight hundred years." }));

    var grid = el("div", { class: "thread-cards" });
    threads.forEach(function (t) {
      grid.appendChild(el("a", { class: "thread-card", href: "#/thread/" + t.id }, [
        el("h2", { text: t.title }),
        el("p", { text: t.question }),
        el("span", { class: "thread-meta", text:
          t.stops.length + " passages · " + threadSpan(t) })
      ]));
    });
    wrap.appendChild(grid);
    return wrap;
  }

  function viewThread(threads, id) {
    var t = threads.filter(function (x) { return x.id === id; })[0];
    if (!t) {
      return el("div", { class: "wrap" }, [
        el("div", { class: "crumbs" }, [
          el("a", { href: "#/threads", text: "Threads" })
        ]),
        el("h1", { text: "No such thread" }),
        el("p", { class: "empty", text:
          "There is no thread by that name. The ones there are are listed " +
          "on the threads page." }),
        el("p", {}, [
          el("a", { class: "chip", href: "#/threads", text: "Every thread" })
        ])
      ]);
    }

    var wrap = el("div", { class: "wrap" });
    wrap.appendChild(el("div", { class: "crumbs" }, [
      el("a", { href: "#/threads", text: "Threads" })
    ]));
    wrap.appendChild(el("h1", { text: t.title }));
    wrap.appendChild(el("p", { class: "lede", text: t.question }));

    var line = el("ol", { class: "thread" });
    t.stops.forEach(function (s, i) {
      var li = el("li", { class: "stop" });

      li.appendChild(el("div", { class: "stop-when" }, [
        el("span", { class: "stop-era", text: s.section || "＋" }),
        el("span", { class: "stop-date", text: s.dates })
      ]));

      var card = el("div", { class: "stop-card" });
      card.appendChild(el("a", {
        class: "stop-ref",
        href: "#/read/" + s.work + "/" + s.chapter + "/v" + s.verses[0].v,
        text: titleCase(s.workTitle) + " · " + s.label
      }));

      s.verses.forEach(function (v) {
        card.appendChild(el("blockquote", { class: "stop-text" }, [
          el("span", { class: "stop-vnum", text: String(v.v) }),
          document.createTextNode(v.t)
        ]));
      });

      card.appendChild(el("p", { class: "stop-why", text: s.why }));
      if (s.aside) {
        card.appendChild(el("p", { class: "stop-aside", text: s.aside }));
      }
      li.appendChild(card);
      line.appendChild(li);
    });
    wrap.appendChild(line);

    wrap.appendChild(el("div", { class: "callout" }, [
      el("p", { text: t.closing })
    ]));

    wrap.appendChild(el("p", { class: "tiny", text:
      "The passages above are the text, reproduced exactly and checked against " +
      "the same files the reader uses; every reference is verified when the " +
      "site is built. The commentary between them is editorial, written for " +
      "this volume." }));

    return wrap;
  }

  /* ================================================================
     QUESTION THREAD BUILDER
     Deterministic evidence retrieval, not an AI theological conclusion.
     ================================================================ */

  function questionTerms(question) {
    var ignored = {a:1, an:1, and:1, are:1, as:1, at:1, be:1, been:1,
      but:1, can:1, could:1, did:1, do:1, does:1, for:1, from:1, had:1,
      has:1, have:1, how:1, i:1, in:1, into:1, is:1, it:1, its:1, me:1,
      my:1, of:1, on:1, or:1, our:1, should:1, tell:1, that:1, the:1,
      their:1, them:1, then:1, there:1, these:1, they:1, this:1, those:1,
      to:1, us:1, was:1, we:1, were:1, what:1, when:1, where:1, which:1,
      who:1, why:1, will:1, with:1, would:1, you:1, your:1, bible:1,
      biblical:1, scripture:1, scriptures:1, verse:1, verses:1, idea:1, ideas:1,
      develop:1, develops:1, developed:1, development:1, change:1, changes:1,
      changed:1, different:1, across:1, through:1, time:1, relate:1, related:1,
      relationship:1, relationships:1, mean:1, means:1, meaning:1, meanings:1,
      teach:1, teaches:1, taught:1, teaching:1, tell:1, tells:1, told:1,
      say:1, says:1, said:1, show:1, shows:1, shown:1, appear:1, appears:1,
      happen:1, happens:1, between:1, about:1, compare:1, compares:1,
      comparison:1, similarities:1, similar:1, connected:1, connect:1,
      connects:1, connection:1, connections:1, describe:1, describes:1,
      explain:1, explains:1, explanation:1, text:1, texts:1, writings:1};
    ignored.happened = 1;
    var seen = {};
    return tokenise(question).filter(function (term) {
      if (term.length < 3 || ignored[term] || seen[term]) return false;
      seen[term] = 1;
      return true;
    });
  }

  function questionTokenMatches(token, term) {
    if (token === term) return true;
    if (token.indexOf(term) !== 0) return false;
    return /^(?:s|es|ed|d|ing|eth|est)$/.test(token.slice(term.length));
  }

  function questionTermPattern(term) {
    var esc = term.replace(/[.*+?^$()|[\]\\]/g, "\\$&");
    return new RegExp("\\b" + esc + "(?:s|es|ed|d|ing|eth|est)?\\b", "i");
  }

  function resolveQuestionWorks(manifest, question) {
    var normQ = " " + fold(question).replace(/[^a-z0-9]+/g, " ").trim() + " ";
    var matched = {};
    if (/\b1\s+enoch\b|\bfirst\s+enoch\b/.test(normQ)) {
      manifest.sections.forEach(function (s) {
        s.works.forEach(function (w) {
          if (w.id.indexOf("1-enoch-") === 0) matched[w.id] = 1;
        });
      });
    }
    if (/\b2\s+enoch\b|\bsecond\s+enoch\b/.test(normQ)) {
      matched["2-enoch-the-book-of-the-secrets-of-enoch"] = 1;
    }
    if (/\b3\s+enoch\b|\bthird\s+enoch\b/.test(normQ)) {
      matched["3-enoch-the-hebrew-book-of-enoch"] = 1;
    }
    manifest.sections.forEach(function (s) {
      s.works.forEach(function (w) {
        var clean = fold(w.title)
          .replace(/\([^)]*\)/g, " ")
          .replace(/[^a-z0-9]+/g, " ").trim();
        if (!clean || clean.length < 4) return;
        if (normQ.indexOf(" " + clean + " ") !== -1) {
          matched[w.id] = 1;
        }
      });
    });
    return matched;
  }

  function resolveQuestionAnchors(question) {
    var normQ = " " + fold(question).replace(/[^a-z0-9]+/g, " ").trim() + " ";
    var anchors = [];
    // 1 Enoch quoted in Jude (Jude 1:14-15 quotes 1 Enoch 1:9)
    if (/\benoch\b/.test(normQ) && /\b(?:jude|quoted|quote|quotes|cite|cited)\b/.test(normQ)) {
      anchors.push({ work: "jude", chapter: 0, verse: 14, boost: 50 });
      anchors.push({ work: "1-enoch-the-book-of-the-watchers-chapters-1-36", chapter: 0, verse: 9, boost: 45 });
    }
    // Paul's missionary journeys in Acts
    if (/\bpaul\b/.test(normQ) && /\b(?:journey|journeys|travel|traveled|travelled|missionary|voyage|trip)\b/.test(normQ)) {
      if (/\b(?:first|1st)\b/.test(normQ)) {
        anchors.push({ work: "acts", chapter: 12, verse: 2, boost: 50 });
        anchors.push({ work: "acts", chapter: 13, verse: 1, boost: 45 });
      } else if (/\b(?:second|2nd)\b/.test(normQ)) {
        anchors.push({ work: "acts", chapter: 15, verse: 6, boost: 50 });
        anchors.push({ work: "acts", chapter: 16, verse: 1, boost: 45 });
      } else if (/\b(?:third|3rd)\b/.test(normQ)) {
        anchors.push({ work: "acts", chapter: 18, verse: 1, boost: 50 });
        anchors.push({ work: "acts", chapter: 19, verse: 1, boost: 45 });
      } else if (/\b(?:rome|shipwreck|fourth|4th)\b/.test(normQ)) {
        anchors.push({ work: "acts", chapter: 26, verse: 1, boost: 50 });
        anchors.push({ work: "acts", chapter: 27, verse: 1, boost: 45 });
      } else {
        anchors.push({ work: "acts", chapter: 12, verse: 2, boost: 45 });
        anchors.push({ work: "acts", chapter: 13, verse: 1, boost: 40 });
      }
    }
    return anchors;
  }

  /* Carefully curated search expansions help ordinary wording find older
     vocabulary in the source texts. They are retrieval hints, not claims that
     the words mean the same thing. The result always shows the actual words
     matched in each verse, and the reader can inspect the cited passage. */
  var QUESTION_RELATED_TERMS = {
    resurrection: ["resurrect", "raised", "rise", "risen", "awake", "immortality"],
    afterlife: ["death", "dead", "soul", "souls", "spirit", "spirits", "grave", "resurrection"],
    satan: ["devil", "adversary", "serpent", "accuser", "dragon"],
    devil: ["satan", "adversary", "serpent", "accuser"],
    adversary: ["satan", "devil", "accuser"],
    angels: ["angel", "messenger", "messengers", "watchers", "spirits"],
    angel: ["angels", "messenger", "messengers", "watchers"],
    watchers: ["angel", "angels", "giants", "nephilim"],
    women: ["woman", "wife", "wives", "mother", "mothers", "daughter", "daughters"],
    woman: ["women", "wife", "wives", "mother", "mothers", "daughter", "daughters"],
    covenant: ["oath", "promise", "sworn", "testament"],
    justice: ["righteous", "righteousness", "mercy", "poor", "widow", "orphan", "judgment"],
    sacrifice: ["offering", "offerings", "burnt", "altar", "priest", "priests"],
    exile: ["captive", "captivity", "babylon", "return", "scattered"],
    messiah: ["christ", "anointed", "king", "kingship"],
    creation: ["created", "create", "beginning", "heavens", "earth", "formed"],
    prayer: ["pray", "prayed", "supplication", "petition"],
    wisdom: ["wise", "understanding", "knowledge", "instruction"],
    god: ["lord", "yahweh", "elohim", "almighty", "creator"],
    jesus: ["christ", "messiah", "anointed", "rabbi", "teacher"],
    sin: ["sins", "sinned", "sinful", "transgression", "iniquity", "trespass", "wickedness"],
    forgiveness: ["forgive", "forgiven", "pardon", "mercy", "atonement"],
    love: ["loved", "loving", "beloved", "charity", "kindness"],
    kingdom: ["king", "kingship", "reign", "throne", "dominion", "rule"],
    prophecy: ["prophet", "prophets", "vision", "oracle", "seer", "foretold"],
    temple: ["sanctuary", "house", "altar", "holy", "priest", "priests"],
    law: ["commandment", "commandments", "statute", "statutes", "ordinance", "torah"],
    faith: ["believe", "believed", "belief", "faithful", "trust", "trusted"],
    heaven: ["heavens", "firmament", "paradise", "throne", "sky"],
    hell: ["gehenna", "hades", "sheol", "pit", "torment"],
    evil: ["wicked", "wickedness", "demon", "demons", "devil", "satan"],
    spirit: ["spirits", "breath", "soul", "souls", "life"]
  };

  function questionSearchTerms(terms) {
    var result = [], seen = {};
    function add(term) {
      if (!term || seen[term]) return;
      seen[term] = 1;
      result.push(term);
    }
    // Keep every original question term ahead of helper vocabulary. A
    // long question must not lose its final subjects because early terms
    // happen to have more curated expansions.
    terms.forEach(add);
    terms.forEach(function (term) {
      (QUESTION_RELATED_TERMS[term] || []).forEach(add);
    });
    return result.slice(0, 36);
  }

  /* --8<-- question-search: end --8<-- */

  function viewQuestionBuilder(manifest, initialQuestion) {
    var wrap = el("div", { class: "wrap" });
    wrap.appendChild(el("div", { class: "crumbs" }, [
      el("a", { href: "#/threads", text: "Threads" })
    ]));
    wrap.appendChild(el("h1", { text: "Ask a question" }));
    wrap.appendChild(el("p", { class: "lede", text:
      "Ask in your own words. The Book and Me searches the library, ranks " +
      "passages by subject-word overlap, and arranges each relevance group " +
      "in the order the writings were composed. " +
      "Save the investigation and add your own notes." }));
    var question = el("textarea", { id: "question-thread-input", rows: 3, maxlength: 500,
      placeholder: "For example: How does the idea of resurrection develop?" });
    var questionLabel = el("label", { class: "sr-only", "for": "question-thread-input",
      text: "Your question" });
    var build = el("button", { class: "chip", type: "button", text: "Build my Thread" });
    var status = el("p", { class: "muted", "aria-live": "polite" });
    var output = el("div", { class: "question-thread-output" });
    wrap.appendChild(questionLabel);
    wrap.appendChild(question);
    wrap.appendChild(el("p", { class: "tiny", text: "Try a question" }));
    var examples = [
      "Where does the idea of Satan come from?",
      "How does resurrection appear across the texts?",
      "What do the texts say about women?",
      "What do the texts say about covenant?",
      "What does the Watchers story tell us?"
    ];
    var examplesRow = el("p", { class: "thread-suggestions" });
    examples.forEach(function (sample) {
      var chip = el("button", { class: "chip", type: "button", text: sample });
      chip.addEventListener("click", function () { question.value = sample; question.focus(); });
      examplesRow.appendChild(chip);
    });
    wrap.appendChild(examplesRow);
    wrap.appendChild(build);
    wrap.appendChild(status);
    wrap.appendChild(output);
    wrap.appendChild(el("p", { class: "tiny", text:
      "This evidence search finds verses containing important words and related source vocabulary. " +
      "It does not infer doctrine or claim every match answers the question. " +
      "At most sixteen passage stops are displayed, so this is an evidence trail, not a complete inventory. " +
      "Quotations come directly from this library; composition dates may be ranges or contested." }));
    wrap.appendChild(el("p", {}, [
      el("a", { class: "chip", href: "#/my-threads", text: "My saved Threads" })
    ]));

    var latest = null;
    build.addEventListener("click", function () {
      var asked = question.value.trim();
      var allTerms = questionTerms(asked);
      var terms = allTerms.slice(0, 10);
      var omittedTerms = allTerms.slice(10);
      var searchTerms = questionSearchTerms(terms);
      output.innerHTML = "";
      latest = null;
      if (asked.length < 8) { status.textContent = "Please enter a fuller question."; return; }
      if (!terms.length) {
        status.textContent = "Add subject words, such as resurrection, covenant or exile.";
        return;
      }
      status.textContent = "Finding passages for: " + terms.join(", ") +
        (searchTerms.length > terms.length ? " and related source vocabulary…" : "…");
      build.disabled = true;

      getJSON("chapters.json").then(function (tbl) {
        var keys = {};
        searchTerms.forEach(function (term) { keys[/^[a-z]/.test(term) ? term[0] : "0"] = 1; });
        return Promise.all(Object.keys(keys).map(function (key) {
          return getJSON("index/" + key + ".json").catch(function () { return { __loadFailed: true }; });
        })).then(function (loaded) {
          var lookup = {};
          var failedIndexKeys = [];
          Object.keys(keys).forEach(function (key, i) {
            if (loaded[i] && loaded[i].__loadFailed) failedIndexKeys.push(key);
            else lookup[key] = loaded[i];
          });
          var candidate = {}, foundTerms = [];
          var namedWorks = resolveQuestionWorks(manifest, asked);
          var anchors = resolveQuestionAnchors(asked);
          var anchorMap = {};
          anchors.forEach(function (a) {
            anchorMap[a.work + "/" + a.chapter] = a;
          });
          // OR retrieval: a real question often uses several words that do
          // not occur together in one verse. Gather the chapters for each
          // searchable subject term, then rank the verses by term overlap.
          searchTerms.forEach(function (term) {
            var table = lookup[/^[a-z]/.test(term) ? term[0] : "0"] || {};
            var postings = {}, matched = false, usable = false;
            Object.keys(table).forEach(function (token) {
              if (!questionTokenMatches(token, term)) return;
              matched = true;
              // A common spelling is skipped, not allowed to suppress rarer
              // indexed variants of the same requested word.
              if (table[token] === 0) return;
              usable = true;
              table[token].forEach(function (id) { postings[id] = 1; });
            });
            if (!matched) return;
            foundTerms.push(term);
            if (usable) Object.keys(postings).forEach(function (id) { candidate[id] = 1; });
          });
          if (!foundTerms.length && !anchors.length) {
            if (failedIndexKeys.length) throw new Error("The library search could not load every index. Your results may be incomplete; please try again.");
            throw new Error("I couldn't find those subject words in the library. Try the names or concepts used in the text.");
          }
          searchTerms = foundTerms;
          var ids = Object.keys(candidate).map(Number);
          if (!ids.length && !anchors.length) throw new Error("Those words are too common to narrow the library. Add a more specific person, place or subject.");
          var byWork = {};
          var seenPair = {};
          function addPair(wid, chIdx, cid) {
            var k = wid + "/" + chIdx;
            if (seenPair[k]) return;
            seenPair[k] = 1;
            (byWork[wid] = byWork[wid] || []).push([cid, chIdx]);
          }
          ids.forEach(function (id) {
            var row = tbl.chapters[id];
            if (row) addPair(row[0], row[1], id);
          });
          anchors.forEach(function (a) { addPair(a.work, a.chapter, -1); });
          var workMeta = {}, order = {};
          manifest.sections.forEach(function (section, si) {
            section.works.forEach(function (work, wi) {
              workMeta[work.id] = { work: work, section: section };
              order[work.id] = si * 1000 + wi;
            });
          });
          var workIds = Object.keys(byWork).filter(function (id) { return !!workMeta[id]; });
          workIds.sort(function (a, b) { return order[a] - order[b]; });
          // Compile each bounded retrieval token once, not once per verse.
          var searchPatterns = searchTerms.map(function (term) {
            return { term: term, pattern: questionTermPattern(term) };
          });
          var matches = [];
          var omittedPerWork = 0;
          var allQuestionHits = {}, allRelatedHits = {};
          function compareMatches(a, b) {
            return b.score - a.score || a.order - b.order ||
              a.chapter - b.chapter || a.verse - b.verse;
          }
          function finish() {
            matches.sort(compareMatches);
            var stops = [], seen = {}, perWork = {};
            matches.forEach(function (hit) {
              var key = hit.stop.work + "/" + hit.stop.chapter;
              if (seen[key] || stops.length >= 16 || (perWork[hit.stop.work] || 0) >= 2) return;
              seen[key] = 1;
              perWork[hit.stop.work] = (perWork[hit.stop.work] || 0) + 1;
              stops.push(hit.stop);
            });
            return {
              stops: stops,
              omittedPerWork: omittedPerWork,
              omittedByDisplayCap: Math.max(0, matches.length - stops.length),
              searchIncomplete: failedIndexKeys.length > 0,
              matchedQuestionTerms: terms.filter(function (term) { return !!allQuestionHits[term]; }),
              unmatchedTerms: terms.filter(function (term) { return !allQuestionHits[term]; }),
              relatedTerms: searchTerms.filter(function (term) {
                return terms.indexOf(term) === -1 && !!allRelatedHits[term];
              })
            };
          }
          function processWork(wid) {
            return getJSON("works/" + wid + ".json").then(function (data) {
              // The final Thread can keep at most two chapters per work.
              // Retain only the best verse for each chapter while scanning,
              // then only that work's best two chapters. Broad questions no
              // longer need an unbounded verse-match array on a phone.
              var bestByChapter = {};
              (byWork[wid] || []).forEach(function (pair) {
                var chapter = data.chapters[pair[1]];
                if (!chapter || !Array.isArray(chapter.verses)) return;
                var anchor = anchorMap[wid + "/" + pair[1]];
                chapter.verses.forEach(function (v) {
                  var text = fold(versePlain(v)).replace(/\s+/g, " ");
                  var hitTerms = searchPatterns.filter(function (entry) {
                    return entry.pattern.test(text);
                  }).map(function (entry) { return entry.term; });
                  var isAnchorVerse = !!(anchor && Number(v.v) === anchor.verse);
                  if (!hitTerms.length && !isAnchorVerse) return;
                  var directHits = hitTerms.filter(function (term) {
                    return terms.indexOf(term) !== -1;
                  });
                  var relatedHits = hitTerms.filter(function (term) {
                    return terms.indexOf(term) === -1;
                  });
                  directHits.forEach(function (term) { allQuestionHits[term] = 1; });
                  relatedHits.forEach(function (term) { allRelatedHits[term] = 1; });
                  var meta = workMeta[wid];
                  var workBonus = namedWorks[wid] && directHits.length ? 25 : 0;
                  var anchorBonus = isAnchorVerse ? anchor.boost : 0;
                  var hit = {
                    // Original question words, named works, and verified anchors outrank helper vocabulary.
                    score: directHits.length * 10 + relatedHits.length + workBonus + anchorBonus,
                    order: order[wid],
                    chapter: pair[1],
                    verse: Number(v.v) || 0,
                    stop: {
                      work: wid, workTitle: meta.work.title, chapter: pair[1],
                      slug: (meta.work.slugs || [])[pair[1]] || String(pair[1] + 1),
                      label: chapter.label || ("Chapter " + (pair[1] + 1)),
                      section: meta.section.roman || "",
                      dates: meta.section.dates || "Date not supplied",
                      sourceLabel: ((manifest.sources || {})[meta.work.source] || {}).label &&
                        meta.work.source !== "web" ? manifest.sources[meta.work.source].label :
                        "See source notes on the chapter page",
                      matchedTerms: hitTerms,
                      matchedQuestionTerms: directHits,
                      matchedRelatedTerms: relatedHits,
                      verses: [{ v: v.v, t: versePlain(v) }]
                    }
                  };
                  var prior = bestByChapter[pair[1]];
                  if (!prior || compareMatches(hit, prior) < 0) bestByChapter[pair[1]] = hit;
                });
              });
              var rankedChapters = Object.keys(bestByChapter).map(function (key) {
                return bestByChapter[key];
              }).sort(compareMatches);
              if (rankedChapters.length > 2) omittedPerWork += rankedChapters.length - 2;
              rankedChapters.slice(0, 2).forEach(function (hit) {
                matches.push(hit);
              });
            });
          }
          function next(i) {
            if (i >= workIds.length) return finish();
            // A small bounded batch avoids a long serial waterfall while
            // keeping the browser from opening one request per work at once.
            var batch = workIds.slice(i, i + 4);
            return Promise.all(batch.map(processWork)).then(function () {
              return next(i + batch.length);
            });
          }
          return next(0);
        });
      }).then(function (result) {
        var stops = result.stops;
        if (!stops.length) throw new Error("No matching passages were found for those subject words. Try a different wording or a more specific person, place or concept.");
        latest = {
          id: "q-" + Date.now().toString(36),
          question: asked,
          terms: terms,
          searchTerms: searchTerms,
          matchedQuestionTerms: result.matchedQuestionTerms,
          unmatchedTerms: result.unmatchedTerms,
          relatedTerms: result.relatedTerms,
          omittedTerms: omittedTerms,
          omittedPerWork: result.omittedPerWork,
          omittedByDisplayCap: result.omittedByDisplayCap,
          searchIncomplete: result.searchIncomplete,
          createdAt: Date.now(),
          stops: stops,
          note: ""
        };
        status.textContent = "Built an evidence trail with " + stops.length +
          " passage stops. Review it before saving.";
        renderGenerated(latest);
      }).catch(function (err) {
        status.textContent = err && err.message ? err.message : "The search could not be completed.";
      }).finally(function () { build.disabled = false; });
    });

    function renderGenerated(thread) {
      output.innerHTML = "";
      output.appendChild(el("h2", { text: thread.question }));
      var metaText = thread.stops.length + " passage stops · question terms: " +
        thread.terms.join(", ");
      if (thread.matchedQuestionTerms && thread.matchedQuestionTerms.length) {
        metaText += " · direct matches: " + thread.matchedQuestionTerms.join(", ");
      }
      if (thread.unmatchedTerms && thread.unmatchedTerms.length) {
        metaText += " · not found literally: " + thread.unmatchedTerms.join(", ");
      }
      if (thread.relatedTerms && thread.relatedTerms.length) {
        metaText += " · related source vocabulary expanded";
      }
      if (thread.omittedTerms && thread.omittedTerms.length) {
        metaText += " · not searched due to the ten-subject limit: " + thread.omittedTerms.join(", ");
      }
      if (thread.omittedPerWork) {
        metaText += " · " + thread.omittedPerWork + " more matching " +
          (thread.omittedPerWork === 1 ? "chapter" : "chapters") + " (showing up to 2 per work)";
      }
      if (thread.omittedByDisplayCap) {
        metaText += " · " + thread.omittedByDisplayCap + " more candidate " +
          (thread.omittedByDisplayCap === 1 ? "stop" : "stops") + " (showing up to 16)";
      }
      if (thread.searchIncomplete) {
        metaText += " · search incomplete: one or more library indexes could not be loaded; results may be missing";
      }
      output.appendChild(el("p", { class: "thread-meta", text: metaText }));
      var line = el("ol", { class: "thread" });
      var stopNodes = [];
      thread.stops.forEach(function (stop) {
        var li = el("li", { class: "stop" });
        stopNodes.push(li);
        li.appendChild(el("div", { class: "stop-when" }, [
          el("span", { class: "stop-era", text: stop.section || "—" }),
          el("span", { class: "stop-date", text: stop.dates })
        ]));
        var card = el("div", { class: "stop-card" });
        card.appendChild(el("a", { class: "stop-ref",
          href: "/read/" + stop.work + "/" + stop.slug + "/",
          text: titleCase(stop.workTitle) + " · " + stop.label }));
        card.appendChild(el("p", { class: "tiny", text:
          "Source edition: " + (stop.sourceLabel || "See source notes on the chapter page") }));
        if (stop.matchedQuestionTerms && stop.matchedQuestionTerms.length) {
          card.appendChild(el("p", { class: "tiny", text:
            "Direct question-word matches: " + stop.matchedQuestionTerms.join(", ") }));
        }
        if (stop.matchedRelatedTerms && stop.matchedRelatedTerms.length) {
          card.appendChild(el("p", { class: "tiny", text:
            "Related source-word matches: " + stop.matchedRelatedTerms.join(", ") }));
        }
        if ((!stop.matchedQuestionTerms || !stop.matchedQuestionTerms.length) &&
            (!stop.matchedRelatedTerms || !stop.matchedRelatedTerms.length)) {
          card.appendChild(el("p", { class: "tiny", text:
            "Matched: " + (stop.matchedTerms || []).join(", ") }));
        }
        stop.verses.forEach(function (v) {
          card.appendChild(el("blockquote", { class: "stop-text" }, [
            el("span", { class: "stop-vnum", text: String(v.v) }),
            document.createTextNode(v.t)
          ]));
        });
        li.appendChild(card);
        line.appendChild(li);
      });
      output.appendChild(line);

      /* Evidence Explorer context is assembled from the library's own
         structured records. It is kept separate from the verse quotation:
         a manuscript can witness a whole work without preserving this
         particular verse, and a place named in a chapter is not proof of a
         journey or a precise archaeological identification. */
      var contextLoading = el("p", { class: "tiny evidence-loading",
        text: "Loading canon, manuscript and place records…" });
      output.appendChild(contextLoading);
      var evidenceBodies = thread.stops.map(function (stop, index) {
        var details = el("details", { class: "evidence-context" });
        var summary = el("summary", { text: "Explore the evidence behind this passage" });
        details.appendChild(summary);
        var body = el("div", { class: "evidence-context-body" });
        body.appendChild(el("p", { class: "tiny evidence-loading",
          text: "Loading the evidence catalogue for this passage…" }));
        var close = el("button", { class: "evidence-close chip", type: "button",
          text: "Close evidence" });
        close.setAttribute("aria-label", "Close evidence for " + stop.label);
        close.addEventListener("click", function () { details.open = false; });
        body.appendChild(close);
        details.appendChild(body);
        stopNodes[index].appendChild(details);
        return body;
      });
      Promise.all([
        getJSON("canon.json"), getJSON("manuscripts.json"),
        getJSON("mentions.json")
      ]).then(function (records) {
        var canon = records[0], manuscripts = records[1], mentions = records[2];
        var booksByWork = {};
        (canon.books || []).forEach(function (book) {
          (book.works || []).forEach(function (wid) {
            (booksByWork[wid] = booksByWork[wid] || []).push(book);
          });
        });
        var shardKeys = {};
        thread.stops.forEach(function (stop) {
          (mentions[stop.work + "/" + stop.chapter] || []).forEach(function (key) {
            shardKeys[/^[a-z]/.test(key) ? key[0] : "0"] = 1;
          });
        });
        return Promise.all(Object.keys(shardKeys).map(function (key) {
          return getJSON("places/" + key + ".json").catch(function () { return {}; });
        })).then(function (shards) {
          var placeTable = {};
          Object.keys(shardKeys).forEach(function (key, i) {
            Object.keys(shards[i]).forEach(function (name) {
              placeTable[name] = shards[i][name];
            });
          });
          thread.stops.forEach(function (stop, index) {
            var body = evidenceBodies[index];
            body.innerHTML = "";
            var details = body.parentNode;
            var close = el("button", { class: "evidence-close chip", type: "button",
              text: "Close evidence" });
            close.setAttribute("aria-label", "Close evidence for " + stop.label);
            close.addEventListener("click", function () { details.open = false; });
            body.appendChild(close);
            var books = booksByWork[stop.work] || [];
            body.appendChild(el("h4", { text: "Canon context" }));
            if (books.length) {
              books.forEach(function (book) {
                var states = Object.keys(book.canons || {}).map(function (key) {
                  return key + ": " + book.canons[key];
                });
                body.appendChild(el("p", { class: "tiny", text:
                  book.name + (book.foldedInto ? " (included within " + book.foldedInto + ")" : "") +
                  " · " + (states.join(" · ") || "No canon classification recorded") }));
                if (book.partialWhy || book.absentWhy) {
                  body.appendChild(el("p", { class: "tiny", text: book.partialWhy || book.absentWhy }));
                }
              });
            } else {
              body.appendChild(el("p", { class: "tiny",
                text: "No canon classification is recorded for this work in the current catalogue." }));
            }
            var witnessIds = (manuscripts.works || {})[stop.work] || [];
            var witnesses = witnessIds.map(function (id) {
              return manuscripts.witnesses && manuscripts.witnesses[id];
            }).filter(Boolean);
            body.appendChild(el("h4", { text: "Manuscript evidence" }));
            if (witnesses.length) {
              body.appendChild(el("h5", { text: "Witnesses linked to this work" }));
              witnesses.forEach(function (witness) {
                var witnessCard = el("section", { class: "evidence-witness" });
                witnessCard.appendChild(el("h5", { text: witness.name }));
                witnessCard.appendChild(el("dl", { class: "evidence-fields" }, [
                  el("dt", { text: "Date" }),
                  el("dd", { text: witness.date || "Date not supplied" }),
                  el("dt", { text: "Discovery / provenance" }),
                  el("dd", { text: witness.found || "Not supplied in this record" }),
                  el("dt", { text: "Holding location" }),
                  el("dd", { text: witness.where || "Not supplied in this record" }),
                  el("dt", { text: "What it preserves" }),
                  el("dd", { text: witness.holds || "Not supplied in this record" }),
                  el("dt", { text: "Why it matters" }),
                  el("dd", { text: witness.why || "Not supplied in this record" }),
                  el("dt", { text: "Image / rights note" }),
                  el("dd", { text: witness.rights || "No rights note supplied" })
                ]));
                if (witness.url) {
                  witnessCard.appendChild(el("a", { class: "evidence-source-link",
                    href: witness.url, target: "_blank", rel: "noopener noreferrer",
                    text: "Open the holding institution's source record" }));
                }
                body.appendChild(witnessCard);
              });
            } else {
              body.appendChild(el("p", { class: "tiny",
                text: "No manuscript witness is linked to this work in the current catalogue." }));
            }
            var keys = (mentions[stop.work + "/" + stop.chapter] || []).filter(function (key) {
              return !!placeTable[key];
            });
            if (keys.length) {
              body.appendChild(el("h4", { text: "Places named in this chapter" }));
              keys.forEach(function (key) {
                var place = placeTable[key];
                var placeCard = el("section", { class: "evidence-place" });
                placeCard.appendChild(el("h5", { text: place.name }));
                placeCard.appendChild(el("p", { class: "tiny", text:
                  "Record type: " + (place.kind || "location") }));
                if (place.note) placeCard.appendChild(el("p", { class: "tiny", text: place.note }));
                body.appendChild(placeCard);
              });
              body.appendChild(el("p", { class: "tiny", text:
                "These are curated place mentions, not a travel sequence. Approximate or disputed locations remain identified as such." }));
            } else {
              body.appendChild(el("h4", { text: "Place records" }));
              body.appendChild(el("p", { class: "tiny",
                text: "No curated place mentions are recorded for this chapter." }));
            }
            body.appendChild(el("p", { class: "tiny evidence-ready",
              text: "Evidence for " + stop.label + " · catalogue records loaded" }));
          });
          if (contextLoading.parentNode) contextLoading.parentNode.removeChild(contextLoading);
        });
      }).catch(function () {
        var message = "The evidence catalogue could not be loaded right now. " +
          "The passage quotations above are still here. Reload this Thread to try again.";
        // Do not leave every opened panel showing an endless loading message
        // after the shared catalogue request has failed. The passage
        // quotations remain usable, and each panel gets an explicit failure
        // state that is distinguishable from a successful empty record.
        evidenceBodies.forEach(function (body) {
          var details = body.parentNode;
          body.innerHTML = "";
          var close = el("button", { class: "evidence-close chip", type: "button",
            text: "Close evidence" });
          close.setAttribute("aria-label", "Close evidence");
          close.addEventListener("click", function () { details.open = false; });
          body.appendChild(close);
          body.appendChild(el("p", { class: "tiny evidence-error", text: message }));
        });
        if (contextLoading.parentNode) contextLoading.textContent =
          "The passage quotations are ready, but the additional evidence catalogue could not be loaded right now. Reload this Thread to try again.";
      });

      output.appendChild(el("p", { class: "tiny", text:
        "These are literal word matches, not an AI-generated conclusion. " +
        "Related search vocabulary broadens retrieval; it does not establish that " +
        "the terms are equivalent. Inspect each quoted passage in context. " +
        "Passages are ranked by word overlap, then ordered by the library's " +
        "composition-order arrangement; " +
        "the dates are scholarly placements, not dates of the events described." }));
      var save = el("button", { class: "chip", type: "button", text: "Save this Thread" });
      save.addEventListener("click", function () {
        if (JSON.stringify(thread).length > 30000) {
          status.textContent = "This Thread is too large to save. Shorten the question or include fewer passages.";
          return;
        }
        var all = store.get("question-threads", []);
        if (!Array.isArray(all)) all = [];
        all = all.filter(function (item) { return item && item.id !== thread.id; });
        all.unshift(thread);
        all = all.slice(0, 100);
        if (!store.set("question-threads", all)) {
          status.textContent = "This browser could not save the Thread. Copy your question and try again.";
          return;
        }
        location.hash = "#/my-thread/" + encodeURIComponent(thread.id);
      });
      output.appendChild(save);
    }
    if (initialQuestion) {
      question.value = initialQuestion;
      setTimeout(function () { build.click(); }, 0);
    }
    return wrap;
  }

  function viewMyQuestionThreads() {
    var wrap = el("div", { class: "wrap" });
    wrap.appendChild(el("h1", { text: "My saved Threads" }));
    wrap.appendChild(el("p", { class: "lede", text:
      "Your private investigations, saved privately in this browser. Export a backup to move them to another device." }));
    var all = store.get("question-threads", []);
    if (!Array.isArray(all) || !all.length) {
      wrap.appendChild(el("p", { class: "empty", text: "You have not saved a Thread yet." }));
    } else {
      all.forEach(function (thread) {
        wrap.appendChild(el("a", { class: "thread-card",
          href: "#/my-thread/" + encodeURIComponent(thread.id) }, [
          el("h2", { text: thread.question }),
          el("p", { text: (thread.stops || []).length + " passage stops · " +
            (thread.terms || []).join(", ") })
        ]));
      });
    }
    wrap.appendChild(el("p", {}, [
      el("a", { class: "chip", href: "#/ask", text: "Ask another question" })
    ]));
    return wrap;
  }

  function viewMyQuestionThread(id) {
    var all = store.get("question-threads", []);
    if (!Array.isArray(all)) all = [];
    var thread = all.filter(function (item) { return item && item.id === id; })[0];
    if (!thread) return el("div", { class: "wrap" }, [
      el("h1", { text: "Thread not found on this device" }),
      el("p", { class: "muted", text: "It may be on another device, or it may not have been saved." }),
      el("a", { class: "chip", href: "#/my-threads", text: "My saved Threads" })
    ]);
    var wrap = el("div", { class: "wrap" });
    wrap.appendChild(el("div", { class: "crumbs" }, [
      el("a", { href: "#/my-threads", text: "My saved Threads" })
    ]));
    wrap.appendChild(el("h1", { text: thread.question }));
    var savedMeta = (thread.stops || []).length + " passage stops · " +
      (thread.terms || []).join(", ");
    if (thread.unmatchedTerms && thread.unmatchedTerms.length) {
      savedMeta += " · not found literally: " + thread.unmatchedTerms.join(", ");
    }
    if (thread.relatedTerms && thread.relatedTerms.length) {
      savedMeta += " · related source vocabulary expanded";
    }
    if (thread.omittedTerms && thread.omittedTerms.length) {
      savedMeta += " · not searched due to the ten-subject limit: " + thread.omittedTerms.join(", ");
    }
    if (thread.omittedPerWork) savedMeta += " · " + thread.omittedPerWork + " more matching " + (thread.omittedPerWork === 1 ? "chapter" : "chapters") + " (showing up to 2 per work)";
    if (thread.omittedByDisplayCap) savedMeta += " · " + thread.omittedByDisplayCap + " more candidate " + (thread.omittedByDisplayCap === 1 ? "stop" : "stops") + " (showing up to 16)";
    if (thread.searchIncomplete) savedMeta += " · search incomplete; some library indexes could not be loaded";
    wrap.appendChild(el("p", { class: "thread-meta", text: savedMeta }));
    var line = el("ol", { class: "thread" });
    (thread.stops || []).forEach(function (stop) {
      var li = el("li", { class: "stop" });
      li.appendChild(el("div", { class: "stop-when" }, [
        el("span", { class: "stop-era", text: stop.section || "—" }),
        el("span", { class: "stop-date", text: stop.dates || "" })
      ]));
      var card = el("div", { class: "stop-card" });
      card.appendChild(el("a", { class: "stop-ref",
        href: "/read/" + stop.work + "/" + stop.slug + "/",
        text: titleCase(stop.workTitle) + " · " + stop.label }));
      card.appendChild(el("p", { class: "tiny", text:
        "Source edition: " + (stop.sourceLabel || "See source notes on the chapter page") }));
      if (stop.matchedQuestionTerms && stop.matchedQuestionTerms.length) {
        card.appendChild(el("p", { class: "tiny", text:
          "Direct question-word matches: " + stop.matchedQuestionTerms.join(", ") }));
      }
      if (stop.matchedRelatedTerms && stop.matchedRelatedTerms.length) {
        card.appendChild(el("p", { class: "tiny", text:
          "Related source-word matches: " + stop.matchedRelatedTerms.join(", ") }));
      }
      if ((!stop.matchedQuestionTerms || !stop.matchedQuestionTerms.length) &&
          (!stop.matchedRelatedTerms || !stop.matchedRelatedTerms.length)) {
        card.appendChild(el("p", { class: "tiny", text:
          "Matched: " + (stop.matchedTerms || []).join(", ") }));
      }
      (stop.verses || []).forEach(function (v) {
        card.appendChild(el("blockquote", { class: "stop-text" }, [
          el("span", { class: "stop-vnum", text: String(v.v) }),
          document.createTextNode(v.t)
        ]));
      });
      li.appendChild(card);
      line.appendChild(li);
    });
    wrap.appendChild(line);
    wrap.appendChild(el("h2", { text: "My notes" }));
    var reflection = el("textarea", { rows: 5, maxlength: 1500,
      placeholder: "Your notes and reflections (private)…" });
    // The shared element helper writes attributes; textarea's current value
    // is a property, not a reflected HTML attribute. Restore it explicitly.
    reflection.value = typeof thread.note === "string" ? thread.note : "";
    wrap.appendChild(reflection);
    var save = el("button", { class: "chip", type: "button", text: "Save notes" });
    save.addEventListener("click", function () {
      var current = store.get("question-threads", []);
      if (!Array.isArray(current)) current = [];
      var found = false;
      var updated = current.map(function (item) {
        if (!item || item.id !== id) return item;
        found = true;
        return Object.assign({}, item, {
          note: reflection.value,
          updatedAt: Date.now()
        });
      });
      if (!found) {
        announce("This Thread is no longer saved on this device.");
        return;
      }
      if (store.set("question-threads", updated)) announce("Your notes are saved.");
      else announce("This browser could not save your notes.");
    });
    wrap.appendChild(save);
    var remove = el("button", { class: "chip", type: "button", text: "Delete this Thread" });
    remove.addEventListener("click", function () {
      var current = store.get("question-threads", []);
      if (!Array.isArray(current)) current = [];
      var remaining = current.filter(function (item) { return item && item.id !== id; });
      if (remaining.length === current.length) {
        announce("This Thread is no longer saved on this device.");
        return;
      }
      if (store.set("question-threads", remaining)) location.hash = "#/my-threads";
      else announce("This browser could not delete the Thread.");
    });
    wrap.appendChild(remove);
    wrap.appendChild(el("p", {}, [
      el("a", { class: "chip", href: "#/ask", text: "Ask another question" }),
      " ",
      el("a", { class: "chip", href: "#/my-threads", text: "All my Threads" })
    ]));
    return wrap;
  }

  /* ================================================================
     SAVED
     ================================================================ */

  /* The backup file, shared by saved verses, the diary and private question
     Threads. One format and one builder, so every personal collection travels together.
   */
  var BACKUP_FORMAT = "thebook.saved";

  function backupAll() {
    var diary = diaryEntries();
    var questionThreads = store.get("question-threads", []);
    if (!Array.isArray(questionThreads)) questionThreads = [];
    if (diary.length) store.set("diary-exported", localDay(new Date()));
    return JSON.stringify({
      format: BACKUP_FORMAT,
      version: 3,
      exported: new Date().toISOString(),
      items: savedItems(),
      diary: diary,
      questionThreads: questionThreads
    }, null, 2);
  }


  var DIARY_KEY = "diary";
  var DIARY_SHADOW = "diary-copy";
  var DIARY_CAP = 1000;

  /* The marks. Not a scale and deliberately not orderable: they are a way
     back to a passage months later, not a score out of four. Nothing
     averages them and nothing ranks a book by them. */
  var MARKS = [
    { id: "settled", label: "Settled something" },
    { id: "unsettled", label: "Unsettled me" },
    { id: "unclear", label: "Still unclear" },
    { id: "stayed", label: "Stayed with me" }
  ];

  function cleanDiary(list) {
    if (!Array.isArray(list)) return null;
    return list.filter(function (e) {
      return e && typeof e === "object" && typeof e.id === "string" &&
             typeof e.took === "string";
    }).map(function (e) {
      if (typeof e.day !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(e.day)) {
        var d = new Date(e.id);
        e.day = isNaN(d) ? "1970-01-01" : localDay(d);
      }
      if (typeof e.why !== "string") e.why = "";
      if (e.ref && (typeof e.ref !== "object" || !e.ref.work)) e.ref = null;
      return e;
    });
  }

  function diaryEntries() {
    var raw = store.get(DIARY_KEY, null);
    var main = cleanDiary(raw);
    if (main && raw.length !== main.length && lsGet(DIARY_KEY) !== null) {
      quarantine(DIARY_KEY, lsGet(DIARY_KEY));
    }
    if (main && main.length) return main;
    /* The main key is gone, unreadable or empty and the shadow is not. This
       is the case the second copy exists for, so it is used rather than
       reported: an empty diary shown to somebody who wrote in it is the
       worst outcome available. */
    var shadow = cleanDiary(store.get(DIARY_SHADOW, null));
    if (shadow && shadow.length) return shadow;
    return main || shadow || [];
  }

  /* Written shadow-first, so that the moment where neither copy is whole is
     as small as it can be made in an API with no transaction. Returns
     whether the entry is really on disk -- the caller promises the reader
     nothing until this is true. */
  /* Set when a write had to drop something, and read by the page so it can
     say so. A saved verse dropped at the cap can be saved again in a second;
     a diary entry dropped at the cap is writing nobody can reproduce, so
     this is the one trim on the site that must never happen quietly. */
  var diaryDropped = 0;

  function writeDiary(list) {
    diaryDropped = Math.max(0, list.length - DIARY_CAP);
    var trimmed = list.slice(0, DIARY_CAP);
    store.set(DIARY_SHADOW, trimmed);
    if (!store.set(DIARY_KEY, trimmed)) return false;
    keepStorage();
    return true;
  }

  /* The local day, not the UTC one. An entry written at eleven at night
     belongs to that evening, and a reader in Auckland should not find it
     filed under yesterday. */
  function localDay(d) {
    var pad = function (n) { return (n < 10 ? "0" : "") + n; };
    return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
  }

  function dayLabel(day) {
    var parts = day.split("-");
    var d = new Date(+parts[0], +parts[1] - 1, +parts[2]);
    return d.toLocaleDateString(undefined,
      { weekday: "long", year: "numeric", month: "long", day: "numeric" });
  }

  function addDiaryEntry(entry) {
    var list = diaryEntries();
    list.unshift(entry);
    return writeDiary(list);
  }

  function removeDiaryEntry(id) {
    return writeDiary(diaryEntries().filter(function (e) { return e.id !== id; }));
  }

  /* What the reader has actually been reading. Facts -- how many sittings,
     over what span, which books recur -- and no more than that. Not a
     streak: a chain of unbroken days makes a missed day a failure and turns
     reading into scorekeeping, which is this site telling somebody how they
     are doing at scripture. It has no business doing that. */
  function diaryShape(list) {
    if (!list.length) return null;
    var days = {}, works = {};
    list.forEach(function (e) {
      days[e.day] = true;
      if (e.ref && e.ref.workTitle) {
        works[e.ref.workTitle] = (works[e.ref.workTitle] || 0) + 1;
      }
    });
    var top = Object.keys(works).sort(function (a, b) {
      return works[b] - works[a] || a.localeCompare(b);
    }).slice(0, 3);
    var dayList = Object.keys(days).sort();
    return {
      entries: list.length,
      days: dayList.length,
      first: dayList[0],
      last: dayList[dayList.length - 1],
      works: top
    };
  }

  /* The plain-text copy. The JSON backup below carries the diary too, but a
     reader who has stopped using this site should be able to keep what they
     wrote without this site being involved in reading it back. Dated
     headings and their paragraphs: printable, pasteable, and legible in
     fifty years by anything that can open a text file. */
  function diaryAsText(list) {
    var out = ["My reading diary", "Kept at thebookandme.com",
               "Exported " + new Date().toLocaleString(), "", ""];
    var day = null;
    list.slice().sort(function (a, b) { return a.id < b.id ? -1 : 1; })
      .forEach(function (e) {
        if (e.day !== day) {
          day = e.day;
          out.push(dayLabel(day), "".padEnd ? "".padEnd(dayLabel(day).length, "-")
                                            : "----------", "");
        }
        if (e.ref) out.push("Read: " + e.ref.title);
        if (e.why) out.push("Why today: " + e.why);
        if (e.took) out.push("", e.took);
        if (e.mark) {
          var m = MARKS.filter(function (x) { return x.id === e.mark; })[0];
          if (m) out.push("", "[" + m.label + "]");
        }
        out.push("", "");
      });
    return out.join("\n");
  }

  /* The form. Used on the diary page and, with a reference already in it,
     from the chapter a reader is sitting in -- which is the moment somebody
     wants to write, and sending them elsewhere to do it loses the thought. */
  function diaryForm(ref, onSaved) {
    var form = el("form", { class: "diary-form" });

    form.appendChild(el("p", {
      class: "diary-reading",
      text: ref ? "About " + ref.title : "Not about one chapter"
    }));

    var why = el("textarea", {
      id: "diary-why", rows: "2",
      placeholder: "A line about why, if there was one"
    });
    var took = el("textarea", {
      id: "diary-took", rows: "6",
      placeholder: "What you took from it"
    });

    form.appendChild(el("label", { for: "diary-why", text: "Why this today" }));
    form.appendChild(why);
    form.appendChild(el("label", { for: "diary-took", text: "What you took from it" }));
    form.appendChild(took);

    /* Radios rather than a select, and with a way back out of the group: a
       mark is optional and a reader who taps one by accident must be able to
       leave it unmarked. */
    var marks = el("fieldset", { class: "diary-marks" }, [
      el("legend", { text: "How it landed (optional)" })
    ]);
    MARKS.forEach(function (m) {
      var id = "mark-" + m.id;
      marks.appendChild(el("input",
        { type: "radio", name: "diary-mark", id: id, value: m.id }));
      marks.appendChild(el("label", { for: id, text: m.label }));
    });
    marks.appendChild(el("button", {
      type: "button", class: "linkish", text: "No mark",
      onclick: function () {
        Array.prototype.forEach.call(
          marks.querySelectorAll("input"), function (i) { i.checked = false; });
      }
    }));
    form.appendChild(marks);

    var status = el("p", { class: "diary-status", role: "status" });
    var save = el("button", { type: "submit", class: "primary", text: "Keep this entry" });
    form.appendChild(el("div", { class: "diary-actions" }, [save, status]));

    var draftKey = "diary-draft" + (ref ? ":" + ref.work + "/" + ref.chapter : "");
    var draft = store.get(draftKey, null);
    if (draft) {
      why.value = draft.why || "";
      took.value = draft.took || "";
    }
    /* Written a moment after typing stops, and at once when the tab is
       hidden, closed or the page changes, so the last few words before a
       phone drops the tab are not the ones lost. The line under the button
       says which happened, in words: kept on this device, or only in this
       tab. */
    var draftTimer = null;
    var saveDraft = function () {
      clearTimeout(draftTimer); draftTimer = null;
      if (took.value.trim() || why.value.trim()) {
        var ok = store.set(draftKey, { why: why.value, took: took.value });
        status.textContent = ok
          ? "Draft saved on this device."
          : "Draft held in this tab only — this browser is not storing anything.";
        status.className = "diary-status" + (ok ? " is-saved" : " is-warn");
      } else {
        store.remove(draftKey);
        status.textContent = "";
      }
    };
    var draftSoon = function () {
      status.textContent = "Saving draft…";
      status.className = "diary-status";
      clearTimeout(draftTimer);
      draftTimer = setTimeout(saveDraft, 400);
    };
    why.addEventListener("input", draftSoon);
    took.addEventListener("input", draftSoon);
    why.addEventListener("blur", function () { if (draftTimer) saveDraft(); });
    took.addEventListener("blur", function () { if (draftTimer) saveDraft(); });
    flushers.push(function () {
      if (draftTimer) saveDraft();
      return form.isConnected || !!draftTimer;
    });
    if (draft && (draft.took || draft.why)) {
      status.textContent = "Your unsent draft, put back.";
    }

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var body = took.value.trim();
      if (!body) {
        status.textContent = "Nothing written yet.";
        took.focus();
        return;
      }
      var checked = form.querySelector("input[name=diary-mark]:checked");
      var now = new Date();
      var entry = {
        id: now.toISOString(),
        day: localDay(now),
        ref: ref || null,
        why: why.value.trim(),
        took: body,
        mark: checked ? checked.value : null
      };
      /* The order here is the promise. Nothing on screen says the entry was
         kept until the write has returned true, and when it has not the text
         stays exactly where it is -- in the box, selectable, still theirs to
         copy somewhere else. Announcing a save that did not happen is how a
         person loses something they cannot write again. */
      clearTimeout(draftTimer); draftTimer = null;
      if (!addDiaryEntry(entry)) {
        status.textContent = "";
        /* The text stays in the box, and there is a way to take it away
           from here that does not depend on this browser at all. */
        if (!form.querySelector(".warn")) {
          form.appendChild(el("p", { class: "warn" }, [
            STORAGE_FAILED + " Your words are still in the box above. ",
            el("button", {
              type: "button", class: "linkish", text: "Download this entry",
              onclick: function (ev) {
                saveFile(diaryAsText([entry]), ev.currentTarget,
                         "diary-entry-" + entry.day + ".txt", "text/plain");
              }
            })
          ]));
        }
        announce(STORAGE_FAILED);
        return;
      }
      why.value = "";
      took.value = "";
      /* Released only here, after the write returned true. Clearing it any
         earlier would throw away the copy that exists precisely because the
         other one might not. */
      store.remove(draftKey);
      status.textContent = "Saved.";
      status.className = "diary-status is-saved";
      if (checked) checked.checked = false;
      announce(diaryDropped
        ? "Entry kept. That is " + DIARY_CAP + " entries, the most this " +
          "browser is asked to hold, so the oldest was removed to make room. " +
          "Keep a copy first if you want it back."
        : "Entry kept.");
      toast("Saved ✓ Entry kept on this device.");
      if (onSaved) onSaved();
    });

    return form;
  }

  var accountScript = null;
  function withAccount(cb) {
    if (window.TheBookAccount) { cb(window.TheBookAccount); return; }
    if (!/^https?:$/.test(location.protocol)) { cb(null); return; }
    if (!accountScript) {
      accountScript = new Promise(function (resolve, reject) {
        var s = document.createElement("script");
        s.src = "assets/sync.js";
        s.onload = resolve; s.onerror = reject;
        document.head.appendChild(s);
      });
    }
    accountScript.then(function () { cb(window.TheBookAccount || null); },
                       function () { accountScript = null; cb(null); });
  }

  /* One dismissible line under the heading, shown only to a reader who has
     something saved, is not signed in and has not said no -- and never again
     once they have. */
  function accountNote(wrap) {
    if (store.get("account", null) || store.get("account-prompt", null)) return;
    if (!savedItems().length && !diaryEntries().length) return;
    withAccount(function (A) {
      if (!A || !wrap.isConnected) return;
      var n = A.prompt({ el: el, announce: announce });
      var h1 = wrap.querySelector("h1");
      if (n) wrap.insertBefore(n, h1 ? h1.nextSibling : wrap.firstChild);
    });
  }

  /* Data arrived from the reader's other device. Redraw what is on screen from
     it, unless they are in the middle of typing -- a sync must never take a
     note out from under the cursor. */
  window.addEventListener("thebook:synced", function (e) {
    if (!e.detail || !e.detail.changed) return;
    applyTheme(store.get("theme", "auto"));
    refreshResume();
    var a = document.activeElement;
    if (a && /^(input|textarea|select)$/i.test(a.tagName)) return;
    if (/^#\/(saved|diary)\b/.test(location.hash)) route();
  });

  /* A removed entry can be put back for as long as the page is open: a stray
     tap on a phone should not be the end of something nobody can rewrite. */
  function offerUndo(entry) {
    var main = document.getElementById("main");
    var h1 = main && main.querySelector("h1");
    if (!h1) return;
    var note = el("p", { class: "diary-undo", role: "status" }, [
      "Entry removed. ",
      el("button", {
        type: "button", class: "linkish", text: "Undo",
        onclick: function () {
          var list = diaryEntries().filter(function (x) { return x.id !== entry.id; });
          list.push(entry);
          list.sort(function (a, b) { return a.id < b.id ? 1 : -1; });
          if (writeDiary(list)) { announce("Entry put back."); route(); }
          else announce(STORAGE_FAILED);
        }
      })
    ]);
    h1.parentNode.insertBefore(note, h1.nextSibling);
  }

  /* Edited in place. The id -- which is also when it was first written --
     stays, so the entry keeps its day and its place; the edit is dated
     beside it. Nothing on screen changes until the write has landed. */
  function editDiaryCard(card, entry) {
    if (card.querySelector(".diary-edit")) return;
    var why = el("textarea", { rows: "2", class: "diary-edit-why",
                               "aria-label": "Why this today" });
    var took = el("textarea", { rows: "6", class: "diary-edit-took",
                                "aria-label": "What you took from it" });
    why.value = entry.why || "";
    took.value = entry.took || "";
    var msg = el("p", { class: "diary-status", role: "status" });
    var box = el("div", { class: "diary-edit" }, [why, took, el("div", { class: "diary-actions" }, [
      el("button", { type: "button", class: "primary", text: "Save changes",
        onclick: function () {
          var body = took.value.trim();
          if (!body) { msg.textContent = "An entry needs some words. Use Remove to delete it."; return; }
          var list = diaryEntries();
          var found = false;
          list.forEach(function (x) {
            if (x.id === entry.id) {
              x.why = why.value.trim(); x.took = body;
              x.edited = new Date().toISOString(); found = true;
            }
          });
          if (!found) { msg.textContent = "That entry is no longer here (was it removed in another tab?)."; return; }
          if (!writeDiary(list)) { msg.textContent = STORAGE_FAILED; announce(STORAGE_FAILED); return; }
          announce("Changes saved.");
          toast("Saved ✓ Changes kept on this device.");
          route();
        } }),
      el("button", { type: "button", text: "Cancel",
        onclick: function () { route(); } }),
      msg
    ])]);
    card.appendChild(box);
    took.focus();
  }

  /* Another tab changed the diary or the saved list. Redraw from it, unless
     somebody is typing here: two tabs must never take words out from under
     the cursor. */
  window.addEventListener("storage", function (ev) {
    if (!ev.key || !/^thebook:(diary|saved)$/.test(ev.key)) return;
    var a = document.activeElement;
    if (a && /^(input|textarea|select)$/i.test(a.tagName) && a.value) return;
    if (/^#\/(saved|diary)\b/.test(location.hash)) route();
  });

  function viewDiary() {
    var wrap = el("div", { class: "wrap" });
    wrap.appendChild(el("h1", { text: "Diary" }));
    accountNote(wrap);

    if (!store.works()) {
      wrap.appendChild(el("p", { class: "warn", text: STORAGE_FAILED }));
    }

    var list = diaryEntries();

    var since = store.get("diary-exported", null);
    var unsaved = since
      ? list.filter(function (e) { return e.day > since; }).length
      : list.length;

    var where = el("p", { class: "diary-where" }, [
      "These entries are kept in this browser, on this device. Closing the " +
      "browser or turning the computer off does not touch them — they are " +
      "here when you come back. Nothing is sent anywhere and nobody else " +
      "can read them, which is also the catch: erasing this site's data, " +
      "getting a new phone or reinstalling the browser takes them with it. ",
      el("strong", {
        class: unsaved ? "diary-unsaved" : null,
        text: !list.length
          ? ""
          : unsaved === 0
            ? "Every entry is in a file you keep, from " + dayLabel(since) + "."
            : (since
                ? unsaved + (unsaved === 1 ? " entry" : " entries") +
                  " written since your last copy on " + dayLabel(since) + "."
                : "No copy kept yet, and " + unsaved +
                  (unsaved === 1 ? " entry" : " entries") + " here.")
      })
    ]);
    /* Said before the room runs out rather than after. A warning that
       arrives with the entry it just cost is a warning that arrives too
       late; at nine in ten the reader can still keep a copy and lose
       nothing. */
    if (list.length >= DIARY_CAP * 0.9) {
      wrap.appendChild(el("p", { class: "warn" },
        [String(list.length) + " entries of " + DIARY_CAP + ", which is the " +
         "most this browser is asked to hold. Past that the oldest is " +
         "removed to make room for a new one. Keeping a copy now means " +
         "nothing is lost when that happens."]));
    }

    if (list.length) {
      wrap.appendChild(el("div", { class: "diary-keep" }, [
        el("button", {
          class: "primary",
          text: "Keep a copy",
          title: "Writes a file with your diary and your saved verses in it",
          onclick: function (e) {
            saveFile(backupAll(), e.currentTarget,
                     "the-book-" + localDay(new Date()) + ".json");
            route();
          }
        }),
        el("button", {
          text: "As plain text",
          title: "The diary alone, as readable text",
          onclick: function (e) {
            saveFile(diaryAsText(diaryEntries()), e.currentTarget,
                     "my-reading-diary-" + localDay(new Date()) + ".txt",
                     "text/plain");
            store.set("diary-exported", localDay(new Date()));
          }
        })
      ]));
    }

    wrap.appendChild(where);

    if (!list.length) {
      wrap.appendChild(el("p", {
        text: "Nothing written yet. A sitting is a chapter, a reason for " +
              "reading it today, and whatever you took from it."
      }));
      wrap.appendChild(diaryForm(null, function () { route(); }));
      return wrap;
    }

    /* What they have been reading, stated. No streak, no target, no verdict
       on the reading itself. */
    var shape = diaryShape(list);
    if (shape) {
      var sentence = fmt(shape.entries) + " sitting" +
        (shape.entries === 1 ? "" : "s") + " over " + fmt(shape.days) + " day" +
        (shape.days === 1 ? "" : "s") +
        (shape.first !== shape.last
          ? ", from " + dayLabel(shape.first) + " to " + dayLabel(shape.last)
          : "") + ".";
      if (shape.works.length) {
        sentence += " Most often: " + shape.works.join(", ") + ".";
      }
      wrap.appendChild(el("p", { class: "diary-shape", text: sentence }));
    }

    wrap.appendChild(el("details", { class: "diary-new" }, [
      el("summary", { text: "Write an entry" }),
      diaryForm(null, function () { route(); })
    ]));

    var day = null;
    list.forEach(function (e) {
      if (e.day !== day) {
        day = e.day;
        wrap.appendChild(el("h2", { class: "diary-day", text: dayLabel(day) }));
      }
      var card = el("article", { class: "diary-entry" });
      if (e.ref) {
        card.appendChild(el("p", { class: "diary-ref" }, [
          el("a", { href: "#/read/" + e.ref.work + "/" + e.ref.chapter,
                    text: e.ref.title })
        ]));
      }
      if (e.why) {
        card.appendChild(el("p", { class: "diary-why", text: e.why }));
      }
      /* text, never html: an entry is the reader's words and is shown as
         written. Anything that looks like markup in it is theirs too. */
      card.appendChild(el("p", { class: "diary-took", text: e.took }));
      if (e.mark) {
        var m = MARKS.filter(function (x) { return x.id === e.mark; })[0];
        if (m) card.appendChild(el("p", { class: "diary-mark", text: m.label }));
      }
      if (e.edited) {
        card.appendChild(el("p", { class: "diary-edited tiny",
          text: "Edited " + new Date(e.edited).toLocaleString() }));
      }
      card.appendChild(el("button", {
        class: "linkish", text: "Edit",
        "aria-label": "Edit this entry",
        onclick: function () { editDiaryCard(card, e); }
      }));
      card.appendChild(el("button", {
        class: "linkish", text: "Remove",
        onclick: function () {
          if (removeDiaryEntry(e.id)) {
            announce("Entry removed.");
            route();
            offerUndo(e);
          }
          else announce(STORAGE_FAILED);
        }
      }));
      wrap.appendChild(card);
    });

    return wrap;
  }

  function viewSaved() {
    var wrap = el("div", { class: "wrap" });
    wrap.appendChild(el("h1", { text: "Saved" }));
    accountNote(wrap);

    // Older builds saved whole chapters under a different key. Carry them
    // over rather than appearing to lose someone's work.
    var legacy = store.get("bookmarks", []);
    if (legacy.length) {
      var merged = savedItems();
      legacy.forEach(function (m) {
        var id = m.at;
        if (!merged.some(function (s) { return s.id === id; })) {
          merged.push({
            id: id, kind: "chapter", work: (m.at || "").split("/")[0],
            workTitle: m.work, chapter: parseInt((m.at || "0/0").split("/")[1], 10) || 0,
            label: m.label, at: 0
          });
        }
      });
      // Order matters, and it used to be wrong: clearing the old key after a
      // failed write threw the reader's bookmarks away to save nothing. The
      // old copy is only released once the new one is known to be on disk.
      if (store.set("saved", merged)) store.set("bookmarks", []);
    }

    if (!store.works()) {
      wrap.appendChild(el("p", { class: "empty", text: STORAGE_FAILED }));
    }

    /* The same warning the diary gives, and for the same reason: said while
       the reader can still act on it rather than alongside the thing it just
       cost them. */
    var held = savedItems().length;
    if (held >= SAVED_CAP * 0.9) {
      wrap.appendChild(el("p", { class: "warn" },
        [String(held) + " of " + SAVED_CAP + ", which is the most this " +
         "browser is asked to hold. Past that, saving something new removes " +
         "the oldest to make room. A copy kept now loses nothing."]));
    }


    /* Version 3 carries saved verses, diary entries and private question Threads.
       Version 1 files still restore without a diary; version 2 files restore
       without Threads. Unknown fields are ignored by older builds, so one
       backup remains portable across versions. */

    /* Merged rather than replaced, and by id, so restoring onto a browser
       that already has notes adds what is missing instead of choosing one of
       the two sets to lose. */
    var restore = function (text, button) {
      var parsed;
      try { parsed = JSON.parse(text); }
      catch (e) {
        announce("That file is not a backup this page can read.");
        flash(button, "Not a backup");
        return;
      }
      var incoming = parsed && parsed.items;
      if (!parsed || parsed.format !== BACKUP_FORMAT || !Array.isArray(incoming)) {
        announce("That file is not a valid personal-data backup.");
        flash(button, "Not a backup");
        return;
      }
      var usable = incoming.filter(function (i) {
        return i && typeof i.id === "string";
      });
      var have = savedItems();
      var known = {};
      have.forEach(function (i) { known[i.id] = true; });
      var added = usable.filter(function (i) { return !known[i.id]; });
      var merged = have.concat(added);
      merged.sort(function (a, b) { return (b.at || 0) - (a.at || 0); });


      /* The diary half, merged by id like the verses and never replacing:
         restoring onto a browser that already has entries adds what is
         missing rather than choosing one of the two sets to lose. A file
         from before the diary existed has no diary key and this does
         nothing, which is what a version 1 restore should do. */
      var addedDiary = 0;
      if (Array.isArray(parsed.diary)) {
        var haveDiary = diaryEntries();
        var seen = {};
        haveDiary.forEach(function (e) { seen[e.id] = true; });
        var newOnes = parsed.diary.filter(function (e) {
          return e && typeof e.id === "string" && typeof e.took === "string"
                 && !seen[e.id];
        });
        if (newOnes.length) {
          var mergedDiary = haveDiary.concat(newOnes);
          mergedDiary.sort(function (a, b) { return a.id < b.id ? 1 : -1; });
          if (writeDiary(mergedDiary)) addedDiary = newOnes.length;
        }
      }

      /* Private question Threads travel in the same backup as verses and
         diary entries. Merge by id; never replace an investigation already
         on this device. Older backups simply have no questionThreads field. */
      var addedThreads = 0;
      if (Array.isArray(parsed.questionThreads)) {
        var haveThreads = store.get("question-threads", []);
        if (!Array.isArray(haveThreads)) haveThreads = [];
        var knownThreads = {};
        haveThreads.forEach(function (t) { if (t && t.id) knownThreads[t.id] = true; });
        var newThreads = parsed.questionThreads.filter(function (t) {
          return t && typeof t.id === "string" && typeof t.question === "string" &&
                 Array.isArray(t.stops) && !knownThreads[t.id];
        });
        if (newThreads.length) {
          var mergedThreads = haveThreads.concat(newThreads)
            .sort(function (a, b) { return (b.createdAt || 0) - (a.createdAt || 0); })
            .slice(0, 100);
          if (store.set("question-threads", mergedThreads)) addedThreads = newThreads.length;
        }
      }

      /* Checked after all three collections rather than before them. */
      if (!added.length) {
        if (addedDiary || addedThreads) {
          var restored = [];
          if (addedDiary) restored.push(addedDiary + " diary entr" + (addedDiary === 1 ? "y" : "ies"));
          if (addedThreads) restored.push(addedThreads + " question Thread" + (addedThreads === 1 ? "" : "s"));
          announce("Restored " + restored.join(" and ") + ".");
          flash(button, "Restored");
          route();
          return;
        }
        announce(usable.length
          ? "Everything in that file was already here."
          : "That backup has nothing in it.");
        flash(button, usable.length ? "Already here" : "Nothing to add");
        return;
      }
      /* Same limit as toggleSave, and the same rule about saying so. A
         backup holding more than the cap used to restore silently short and
         then report the full number added, which is a restore that says it
         put back more than it did. */
      var lost = Math.max(0, merged.length - SAVED_CAP);
      if (!store.set("saved", merged.slice(0, SAVED_CAP))) {
        announce(STORAGE_FAILED);
        flash(button, "Could not save");
        return;
      }
      keepStorage();


      announce("Restored " + added.length + " saved item" +
               (added.length === 1 ? "" : "s") +
               (addedDiary ? " and " + addedDiary + " diary entr" +
                             (addedDiary === 1 ? "y" : "ies") : "") +
               (addedThreads ? " and " + addedThreads + " question Thread" +
                               (addedThreads === 1 ? "" : "s") : "") + "." +
               (lost ? " " + lost + " of the oldest did not fit and were not " +
                       "kept: this browser is asked to hold " + SAVED_CAP +
                       ". The file still has them." : ""));
      route();
    };

    /* Hidden from the accessibility tree rather than merely off-screen. It
       is not a control: the button beside it is, and this is the thing that
       button reaches for. Left visible to a screen reader it is an unlabelled
       file input in the tab order -- which is what axe called critical, and
       it was right. */
    var picker = el("input", {
      type: "file", accept: ".json,application/json", class: "sr-only",
      tabindex: "-1", "aria-hidden": "true"
    });
    picker.addEventListener("change", function () {
      var file = picker.files && picker.files[0];
      if (!file) return;
      var button = picker.__button;
      var reader = new FileReader();
      reader.onload = function () { restore(String(reader.result), button); };
      reader.onerror = function () {
        announce("That file could not be read.");
        flash(button, "Could not read");
      };
      reader.readAsText(file);
      /* Cleared so choosing the same file twice in a row still fires. */
      picker.value = "";
    });

    var items = savedItems();
    if (!items.length) {
      wrap.appendChild(el("p", { class: "empty", text:
        "Nothing saved yet. Tap any verse number to save that verse, or use " +
        "Save at the top of a chapter to keep the whole thing. Everything is " +
        "stored in this browser only — nothing is sent anywhere, and nobody " +
        "else can see it." }));
      wrap.appendChild(el("div", { class: "toolbar" }, [
        el("button", {
          class: "chip", text: "Restore from a file",
          title: "Bring back saved verses from a backup file",
          onclick: function (e) { picker.__button = e.currentTarget; picker.click(); }
        })
      ]));
      wrap.appendChild(picker);
      return wrap;
    }

    var verses = items.filter(function (i) { return i.kind === "verse"; });
    wrap.appendChild(el("p", { class: "muted", text:
      items.length + (items.length === 1 ? " item" : " items") + ", " +
      verses.length + " of them individual verses. Most recent first, stored " +
      "in this browser only." }));

    /* Three ways out, because saved verses are working notes and the next
       place they go is different every time: a document, a bibliography, or
       a file that outlives this browser. Everything here lives in local
       storage only, so being able to get it out is not a convenience. */
    var asText = function () {
      return items.map(function (i) {
        var ref = titleCase(i.workTitle || i.work) + " " + i.label +
                  (i.v ? ":" + i.v : "");
        return i.t ? "“" + i.t + "”\n— " + ref +
                     (i.note ? "\nNote: " + i.note : "") : ref;
      }).join("\n\n");
    };

    var asCitations = function (style) {
      return items.map(function (i) {
        var one = citation(MANIFEST, i, style);
        return i.note && style !== "bibtex" ? one + "\nNote: " + i.note : one;
      }).join(style === "bibtex" ? "\n\n" : "\n\n");
    };

    var tools = el("div", { class: "toolbar" }, [
      el("button", {
        class: "chip", text: "Back up all my work",
        title: "Write everything saved here to a file you keep",
        onclick: function (e) { saveFile(backupAll(), e.currentTarget); }
      }),
      el("button", {
        class: "chip", text: "Restore from a file",
        title: "Add saved verses, diary entries and private Threads from a backup file",
        onclick: function (e) { picker.__button = e.currentTarget; picker.click(); }
      }),
      el("button", {
        class: "chip", text: "Copy all as text",
        onclick: function (e) { copyText(asText(), e.currentTarget,
                                         "All saved items copied"); }
      }),
      el("button", {
        class: "chip", text: "Copy as citations",
        onclick: function (e) { copyText(asCitations("plain"), e.currentTarget,
                                         "Citations copied"); }
      }),
      el("button", {
        class: "chip", text: "Copy as BibTeX",
        onclick: function (e) { copyText(asCitations("bibtex"), e.currentTarget,
                                         "BibTeX copied"); }
      })
    ]);
    wrap.appendChild(tools);
    wrap.appendChild(picker);

    /* Said once, here, where the button that answers it is. Not on the verse
       menu and not after every save: a reader saving a verse is told the true
       thing already, which is that it was saved. This is the standing fact
       about where it was saved to, and it belongs beside the way out. */
    wrap.appendChild(el("p", { class: "muted tiny", text:
      "Saved verses live in this browser and nowhere else. A browser can "
      + "clear them without warning — Safari removes a site's storage after "
      + "about a week without a visit — and they do not follow you to another "
      + "device, or to this site installed to a home screen. Backing up to a "
      + "file is what survives that." }));

    var list = el("div", { class: "results" });
    items.forEach(function (item) {
      var href = "#/read/" + item.work + "/" + item.chapter +
                 (item.v ? "/v" + item.v : "");
      var row = el("article", { class: "saved-row" });

      row.appendChild(el("div", { class: "result-ref" }, [
        el("a", { href: href, text: titleCase(item.workTitle || item.work) +
                   " · " + item.label + (item.v ? ":" + item.v : "") })
      ]));

      if (item.t) {
        row.appendChild(el("blockquote", { class: "saved-text", text: item.t }));
      }

      var note = el("textarea", {
        class: "saved-note", rows: "2",
        placeholder: "Add a note to yourself…",
        "aria-label": "Your note on " + (item.workTitle || item.work) +
                      " " + item.label
      });
      note.value = item.note || "";
      /* Kept as it is typed, not only when the box loses focus: a note typed
         and followed by a closed tab or a reload used to be lost, because
         the only thing that wrote it was the change event. */
      var noteMsg = el("span", { class: "saved-note-status tiny", role: "status" });
      var noteTimer = null;
      var writeNote = function (said) {
        clearTimeout(noteTimer); noteTimer = null;
        var all = savedItems();
        var hit = false;
        all.forEach(function (s) { if (s.id === item.id) { s.note = note.value; hit = true; } });
        if (!hit) return;
        var ok = store.set("saved", all);
        noteMsg.textContent = ok ? "Note saved" : "Not saved: this browser is not storing anything";
        noteMsg.className = "saved-note-status tiny " + (ok ? "is-saved" : "is-warn");
        if (!ok) announce(STORAGE_FAILED);
        else if (said) announce("Note saved");
      };
      note.addEventListener("input", function () {
        noteMsg.textContent = "Saving…";
        clearTimeout(noteTimer);
        noteTimer = setTimeout(writeNote, 400);
      });
      note.addEventListener("change", function () { writeNote(true); });
      flushers.push(function () {
        if (noteTimer) writeNote();
        return note.isConnected;
      });
      row.appendChild(note);
      row.appendChild(noteMsg);

      row.appendChild(el("button", {
        class: "chip", text: "Remove",
        "aria-label": "Remove " + (item.workTitle || item.work) + " " + item.label,
        onclick: function () {
          var kept = savedItems().filter(function (s) { return s.id !== item.id; });
          if (!store.set("saved", kept)) { announce(STORAGE_FAILED); return; }
          row.remove();
          announce("Removed from saved");
        }
      }));

      list.appendChild(row);
    });
    wrap.appendChild(list);
    return wrap;
  }


  var speech = window.speechSynthesis;
  var SPEECH_OK = !!(speech && typeof window.SpeechSynthesisUtterance === "function");

  var SECONDS = 13, PER_SECOND = 15, CAP = 400, FLOOR = 110;

  function maxChars(rate) {
    var n = Math.round(SECONDS * PER_SECOND * (rate || 1));
    return Math.max(FLOOR, Math.min(CAP, n));
  }

  /* --8<-- speakable: start --8<-- */
  var EDITORIAL = /[†‡+<>[\]{}®©™°§¶•¢£¥€$#%*«»^¬■|\\_&]/g;

  var ROMAN = /\b(?=[MDCLXVI]{2,}\b)M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})\b\./g;
  var ROMAN_VALUE = { I: 1, V: 5, X: 10, L: 50, C: 100, D: 500, M: 1000 };
  var PAD = "          ";

  function fromRoman(text) {
    var total = 0, highest = 0;
    for (var i = text.length - 1; i >= 0; i--) {
      var v = ROMAN_VALUE[text.charAt(i)];
      total = v < highest ? total - v : total + v;
      if (v > highest) highest = v;
    }
    return total;
  }

  var DOUBLE_DASH = /--/g;

  function speakable(text) {
    return text.replace(EDITORIAL, " ")
               .replace(DOUBLE_DASH, ", ")
               .replace(ROMAN, function (m) {
                 var said = String(fromRoman(m.slice(0, -1))) + ".";
                 if (said.length > m.length) return m;
                 return said + PAD.slice(0, m.length - said.length);
               });
  }
  /* --8<-- speakable: end --8<-- */

  var NO_VOICE =
    "This device has no speech voice for the page to read with. Voices are " +
    "installed by the operating system rather than by a website — adding one " +
    "in your system's speech or accessibility settings will turn this on.";

  function sentenceSpans(text) {
    var out = [], start = 0, i = 0, n = text.length;
    while (i < n) {
      var c = text.charAt(i);
      if (c === "." || c === "!" || c === "?") {
        var j = i + 1;
        while (j < n && /["'’”)\]]/.test(text.charAt(j))) j++;
        if (j >= n || /\s/.test(text.charAt(j))) {
          while (j < n && /\s/.test(text.charAt(j))) j++;
          out.push({ start: start, text: text.slice(start, j) });
          start = j; i = j;
          continue;
        }
      }
      i++;
    }
    if (start < n) out.push({ start: start, text: text.slice(start) });
    return out;
  }

  var CLAUSE_END = /[,;:—–)]["'’”]?\s*$/;

  /* A piece has to be worth the pause it ends on. Kept proportional to the
     budget rather than fixed, so that at a slow speed -- where the budget is
     small -- the rule does not demand a piece longer than the budget allows
     and give up on clause breaks altogether. */
  function minPiece(limit) { return Math.round(limit * 0.45); }

  function splitLong(span, limit) {
    var re = /\S+\s*/g, m, toks = [];
    while ((m = re.exec(span.text))) toks.push({ text: m[0], at: m.index });
    if (!toks.length) return [span];

    var out = [], i = 0;
    while (i < toks.length) {
      var len = 0, j = i, clause = -1, least = minPiece(limit);
      while (j < toks.length && (len === 0 || len + toks[j].text.length <= limit)) {
        len += toks[j].text.length;
        j++;
        if (len >= least && CLAUSE_END.test(toks[j - 1].text)) clause = j;
      }
      // The tail of a sentence already ends where the sentence does; only a
      // piece with more coming after it is worth pulling back to a pause.
      var end = (j < toks.length && clause > i) ? clause : j;
      var text = "";
      for (var k = i; k < end; k++) text += toks[k].text;
      out.push({ start: span.start + toks[i].at, text: text });
      i = end;
    }
    return out;
  }

  function chunk(text, limit) {
    var out = [], cur = null;
    limit = limit || maxChars(1);

    function flush() { if (cur) { out.push(cur); cur = null; } }

    sentenceSpans(text).forEach(function (s) {
      if (s.text.length > limit) {
        flush();
        splitLong(s, limit).forEach(function (p) { out.push(p); });
        return;
      }
      if (cur && cur.text.length + s.text.length <= limit) cur.text += s.text;
      else { flush(); cur = { start: s.start, text: s.text }; }
    });
    flush();
    return out.length ? out : [{ start: 0, text: text }];
  }


  var GOOD    = /(natural|neural|premium|enhanced|siri|wavenet|studio|journey|online)/i;
  var GOOGLE  = /^google\b/i;
  /* The engines that sound synthetic however they are driven, and the SAPI5
     "Desktop" voices Windows keeps for compatibility. */
  var POOR    = /(espeak|festival|flite|pico|klatt|robosoft|mbrola|compact|\bdesktop\b)/i;
  /* The novelties and the MacinTalk set, by name, because that is how they
     arrive. Any of them can still be chosen; none is ever chosen for you. */
  var NOVELTY = /^(albert|bad news|bahh|bells|boing|bubbles|cellos|deranged|good news|hysterical|jester|junior|kathy|organ|pipe organ|princess|ralph|superstar|trinoids|whisper|wobble|zarvox|agnes|bruce|fred|vicki|victoria)\b/i;
  /* Apple's standard English voices, which carry no marker in their names. */
  var MODERN  = /^(alex|allison|ava|aaron|daniel|evan|fiona|joelle|karen|moira|nathan|nicky|noelle|rishi|samantha|serena|susan|tessa|tom|zoe)\b/i;

  var APPLE_BETTER  = /\b(premium|enhanced)\b/i;
  var APPLE_COMPACT = /\bcompact\b/i;

  function isEnglish(v) { return /^en(-|_|$)/i.test(v.lang || ""); }

  /* Three drawers rather than a ranking the reader cannot see: what to use,
     what else is here, and what not to be surprised by. */
  function voiceTier(v) {
    var name = v.name || "", uri = v.voiceURI || "";
    if (NOVELTY.test(name) || !isEnglish(v)) return 2;
    // Apple's own tiering, where it keeps it, and ahead of the name so a
    // compact Samantha is not promoted on the strength of being a Samantha.
    if (APPLE_BETTER.test(uri)) return 0;
    if (APPLE_COMPACT.test(uri)) return 1;
    if (POOR.test(name)) return 1;
    if (GOOD.test(name) || GOOGLE.test(name) || MODERN.test(name) ||
        v.localService === false) return 0;
    return 1;
  }

  function voiceScore(v) {
    var name = v.name || "";
    var lang = (v.lang || "").replace("_", "-");
    var here = (navigator.language || "en-US").replace("_", "-");
    var s = 0;

    // The library is English. A Polish voice reading Amos is not a matter of
    // taste, so language outranks everything else in the sort.
    if (isEnglish(v)) {
      s += 1000;
      if (lang.toLowerCase() === here.toLowerCase()) s += 20;
      else if (/^en-(us|gb)$/i.test(lang)) s += 12;
    }

    if (NOVELTY.test(name)) s -= 500;
    else if (POOR.test(name)) s -= 200;

    if (GOOD.test(name)) s += 60;
    if (GOOGLE.test(name)) s += 45;
    if (MODERN.test(name)) s += 30;
    // Where Apple writes the quality, so a downloaded voice outranks the
    // stock one of the same name rather than tying with it.
    var uri = v.voiceURI || "";
    if (APPLE_BETTER.test(uri)) s += 70;
    else if (APPLE_COMPACT.test(uri)) s -= 40;
    // Chrome and Android synthesise their good voices on a server and their
    // stopgaps on the device, so this is a quality signal as much as a
    // network one. Safari runs everything locally and simply scores flat.
    if (v.localService === false) s += 15;
    if (v.default) s += 2;
    return s;
  }

  var voices = [];
  function loadVoices() {
    if (!SPEECH_OK) return;
    voices = (speech.getVoices() || []).slice();
    var order = [];
    voices.forEach(function (v, i) { order.push({ v: v, i: i, s: voiceScore(v) }); });
    // Sorted best first, and by the drawer's own order where the score ties,
    // so the list does not reshuffle itself between visits.
    order.sort(function (a, b) { return b.s - a.s || a.i - b.i; });
    voices = order.map(function (o) { return o.v; });
  }
  if (SPEECH_OK) {
    loadVoices();
    speech.addEventListener("voiceschanged", function () {
      loadVoices();
      if (player) fillVoices();
    });
  }

  function chosenVoice() {
    var want = store.get("listen-voice", null);
    var found = null;
    // Some engines renumber their voice URIs between releases; the name is
    // the more durable half of a saved choice, so it is the fallback.
    voices.forEach(function (v) { if (!found && v.voiceURI === want) found = v; });
    voices.forEach(function (v) { if (!found && v.name === want) found = v; });
    return found || voices[0] || null;
  }


  /* The one line to change when the audio moves. It is an Internet Archive
     item because the texts are public domain and so is their reading, and
     because 1.79 GB cannot live in the Pages artifact — that caps at 1 GB. */
  var AUDIO_BASE = "https://archive.org/download/the-book-read-aloud/";
  /* Same bytes, with a header that lets this page read them. The download
     URL above redirects onto a CDN that does not send a CORS header for
     the audio, so the bytes cannot be retyped from there. This host does. */
  var AUDIO_CORS = "https://cors.archive.org/cors/the-book-read-aloud/";

  var AUDIO_META = "https://archive.org/metadata/the-book-read-aloud/metadata";

  var AUDIO_PUBLISHED =
        document.documentElement.getAttribute("data-audio") === "published";

  function audioFormat() {
    try {
      var probe = document.createElement("audio");
      if (!probe.canPlayType) return "opus";   // too old to ask; let it try
      var ogg = probe.canPlayType('audio/ogg; codecs="opus"');
      var m4a = probe.canPlayType('audio/mp4; codecs="mp4a.40.2"') ||
                probe.canPlayType("audio/mp4");
      if (ogg === "probably") return "opus";
      if (m4a) return "m4a";
      if (ogg) return "opus";
      return null;
    } catch (e) {
      return "opus";
    }
  }

  var AUDIO_FORMAT = audioFormat();

  (function releaseTheStuckVoice() {
    var KEY = "listen-voice-reset";
    var THIS_TIME = "m4a-2026-09";
    try {
      if (store.get(KEY, null) === THIS_TIME) return;
      if (store.get("listen-voice", null) === "device") {
        store.set("listen-voice", null);
      }
      store.set(KEY, THIS_TIME);
    } catch (e) { /* storage is not required for the reader to work */ }
  }());

  var AUDIO_OK = AUDIO_PUBLISHED &&
                 typeof window.Audio === "function" && !window.__BOOK__ &&
                 !!AUDIO_FORMAT;

  var aud = {
    el: null,       // one <audio>, reused across chapters
    index: null,    // [[verse, start, end], ...] for the chapter loaded
    key: null,      // which chapter that is
    want: false,    // the reader has asked for the recorded voice
    tried: {},      // chapters already looked for, so a miss is asked once
    waiting: 0,     // a pace pause is running; ignore the transport meanwhile
    /* The recording failed to play in this page. Enough to stop asking for
       it again and again in one session, and deliberately not written down:
       the next visit tries afresh, because whatever went wrong is usually
       over by then. */
    failedHere: false,
    /* Which verse the pace rest has already been taken for, so it is taken
       once rather than on every tick of the silence that follows it. -1 is
       none, and anything that moves the playhead puts it back there. */
    rested: -1,
    /* Firefox plays a blob we typed ourselves. blobUrl is that object URL,
       blobFor is the chapter it belongs to, blobGen throws away a fetch that
       a later seek has already replaced, and loadingBlob keeps a stale
       error from the previous source from being read as this one failing. */
    blobUrl: null,
    blobFor: null,
    blobGen: 0,
    loadingBlob: false,
    /* A reader who scrolls the page is looking at something else. The
       follow waits, then takes the line back. A stream that nobody
       touches never sets this, so the page keeps moving on its own. */
    userHold: 0
  };

  /* Asked once a session rather than once a chapter, and asked once even if
     six things ask at the same moment: everything that wants to know waits on
     the one request in flight. */
  var audioItem = {
    state: "unknown",   // "unknown" | "checking" | "present" | "absent"
    waiting: []         // callbacks held while the one request is in flight
  };

  function audioItemReady(done) {
    if (audioItem.state === "present") { done(true); return; }
    if (audioItem.state === "absent") { done(false); return; }

    audioItem.waiting.push(done);
    if (audioItem.state === "checking") return;
    audioItem.state = "checking";

    fetchJSON(AUDIO_META, function (meta) {
      // A network failure is not an answer. Treating an unreachable
      // archive.org as a missing collection would take the reading away from
      // everyone on a flaky connection and not give it back until they
      // reloaded, which is the worse of the two mistakes: the reading is
      // most wanted by the people least able to fetch it reliably.
      if (meta === null) {
        audioItem.state = "unknown";
      } else {
        /* Present is "the archive answered with something about an item".
           The sub-path wraps it in result; the bare path, which the suites
           and any older cached copy still speak, answers files/metadata at
           the top level; a missing item answers an error, or {}. Anything
           with an error in it is absent whatever else it carries. */
        audioItem.state = (!meta.error &&
                           (meta.result || meta.files || meta.metadata))
                          ? "present" : "absent";
      }
      var present = audioItem.state === "present";
      var waiting = audioItem.waiting;
      audioItem.waiting = [];
      if (audioItem.state === "absent") {
        // Stop offering it, and stop the reader's saved choice pointing at
        // it -- otherwise every chapter starts by asking for a voice that
        // does not exist and falling back from it.
        if (store.get("listen-voice", null) === "recorded") {
          store.set("listen-voice", "device");
        }
        if (player) fillVoices();
      }
      waiting.forEach(function (fn) { fn(present); });
    });
  }

  function audioWanted() {
    if (!AUDIO_OK) return false;
    // Already tried and failed in this page; do not spend every chapter
    // finding that out again. A reload asks once more.
    if (aud.failedHere) return false;
    var want = store.get("listen-voice", null);
    if (want === "recorded") return true;
    /* Any other saved value is a device voice chosen by hand -- a voiceURI
       or a voice name -- and is as much a choice as "device" is. Only the
       absence of one falls through to the default below. */
    if (want !== null) return false;
    return audioItem.state !== "absent";
  }

  function chapterKey(ctx) {
    return ctx ? ctx.work + "/" + ctx.chapter : null;
  }

  /* The offsets for a chapter, or null if there is no reading of it.

     Not every chapter has one. A chapter with no file on the archive falls
     back to the device engine. A miss is remembered so that paging through
     a work does not ask for the same missing file twice. */
  function loadAudioIndex(ctx, done) {
    var key = chapterKey(ctx);
    if (!key) { done(null); return; }
    if (aud.key === key && aud.index) { done(aud.index); return; }
    if (aud.tried[key] === false) { done(null); return; }

    // Is there a collection at all, before asking it for one chapter.
    audioItemReady(function (present) {
      if (!present) { done(null); return; }

      /* The download URL redirects chapter indexes to an IA CDN host.
         Firefox checks that redirect against CSP before fetchJSON can read
         the response, just as it does for the recording itself. The CORS
         gateway serves the same JSON with an allow-origin header. */
      var indexBase = needsTypedAudio() ? AUDIO_CORS : AUDIO_BASE;
      fetchJSON(indexBase + ctx.work + "/" + ctx.chapter + ".json",
        function (data) {
          if (!data || !data.v || !data.v.length) {
            aud.tried[key] = false;
            done(null);
            return;
          }
          aud.tried[key] = true;
          aud.key = key;
          aud.index = data;
          done(data);
        });
    });
  }

  function fetchJSON(url, done) {
    try {
      fetch(url, { mode: "cors" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(done)
        .catch(function () { done(null); });
    } catch (e) { done(null); }
  }

  function buildAudioItems(passages, index) {
    var byVerse = {};
    var paraOrdinal = 0;
    passages.forEach(function (p) {
      if (p.verse) {
        if (!byVerse[p.verse]) byVerse[p.verse] = p;
      } else if (p.unit === "paragraph") {
        paraOrdinal += 1;
        if (!byVerse[paraOrdinal]) byVerse[paraOrdinal] = p;
      }
    });

    var items = [];
    index.v.forEach(function (row, i) {
      var p = byVerse[row[0]];
      if (!p) return;
      items.push({
        el: p.el, node: p.node, start: 0, text: p.text,
        verse: p.verse, unit: p.unit, ordinal: i + 1,
        a: row[1], b: row[2]
      });
    });
    return items;
  }

  function audioElement() {
    if (aud.el) return aud.el;
    var a = new Audio();
    a.preload = "none";

    a.addEventListener("timeupdate", function () { audioTick(); });
    a.addEventListener("ended", function () {
      if (!nar.playing || !usingAudio()) return;
      chapterFinished();
    });
    a.addEventListener("error", function () {
      if (!usingAudio() || aud.loadingBlob) return;
      fallBackToDevice("The recording could not be played — using this " +
                       "device's own voice instead.");
    });
    aud.el = a;
    return a;
  }

  function usingAudio() {
    return nar.engine === "recorded";
  }

  var BAKED_REST = 350;

  var SEEK_LEAD = 0.12;

  function seekTarget(item) {
    return Math.max(0, item.a - SEEK_LEAD);
  }


  function audioTick() {
    if (!usingAudio() || !nar.playing || aud.waiting) return;
    var a = aud.el, items = nar.items;
    if (!a || !items.length) return;

    // The sleep timer is checked between pieces on the device side; here the
    // transport is what ticks, so it is checked here.
    if (nar.sleepAt && Date.now() > nar.sleepAt) {
      stopListening("Listening stopped — sleep timer.");
      return;
    }

    var t = a.currentTime;
    var at = nar.at;

    // Which verse the playhead is in. Normally the next one along, so this
    // walks rather than searches.
    //
    // Forwards only from where a seek put us. audioPlayFrom() aims SEEK_LEAD
    // before the verse, into the rest in front of it, so for that moment the
    // playhead really is inside the previous verse's trailing silence -- and
    // walking back into it would say the reader is a verse behind where they
    // asked to be, mark that verse on the page, and then find itself past its
    // end with a pace rest owing, which pauses the transport a breath after
    // every jump. The lead-in is silence being crossed on the way in, not a
    // position to report.
    while (at + 1 < items.length && t >= items[at + 1].a) at++;
    while (at > 0 && t < items[at].a - SEEK_LEAD) at--;

    if (at !== nar.at) {
      nar.at = at;
      mark(items[at]);
      updatePlayer();
    }

    // Past the end of this verse, with more to come: take the extra rest the
    // pace asks for beyond what the file already carries.
    //
    // Not while the playhead is still short of the verse being read. A seek
    // lands SEEK_LEAD before it, and a verse whose own start is still ahead
    // of the playhead has not been read yet, so it has no rest owing after
    // it -- t >= item.b is only past the end when it is also past the start.
    var item = items[nar.at];
    if (item && nar.at + 1 < items.length && t >= item.a && t >= item.b &&
        aud.rested !== nar.at) {
      var extra = restAfter(item, items[nar.at + 1]) - BAKED_REST;
      if (extra > 200) {
        var gen = nar.gen;
        aud.rested = nar.at;
        aud.waiting = 1;
        a.pause();
        setTimeout(function () {
          aud.waiting = 0;
          if (gen === nar.gen && nar.playing && usingAudio()) a.play();
        }, extra);
      } else {
        // Nothing owing at this pace, but the verse is still spent: without
        // this the check runs again on every tick for the rest of the gap.
        aud.rested = nar.at;
      }
    }

    followReading();
  }

  function followReading() {
    if (aud.userHold && Date.now() < aud.userHold) return;
    var item = nar.items[nar.at];
    var a = aud.el;
    if (!item || !item.el || !item.el.isConnected || !a) return;

    var next = nar.items[nar.at + 1];
    var top = item.el.getBoundingClientRect().top + window.scrollY;
    var nextTop = next && next.el && next.el.isConnected
      ? next.el.getBoundingClientRect().top + window.scrollY
      : top + item.el.offsetHeight;
    var span = item.b - item.a;
    if (!(span > 0.05)) span = 0.05;
    var p = (a.currentTime - item.a) / span;
    if (p < 0) p = 0;
    if (p > 1) p = 1;

    var want = top + (nextTop - top) * p - window.innerHeight * 0.32;
    if (want < 0) want = 0;
    var delta = want - window.scrollY;
    if (delta < 1 && delta > -1) return;
    if (reducedMotion() || delta > window.innerHeight ||
        delta < -window.innerHeight) {
      window.scrollTo(0, want);
      return;
    }
    window.scrollTo(0, window.scrollY + delta * 0.35);
  }

  function holdFollow() {
    if (!nar.playing || !usingAudio()) return;
    aud.userHold = Date.now() + 6000;
  }

  window.addEventListener("wheel", holdFollow, { passive: true });
  window.addEventListener("touchmove", holdFollow, { passive: true });
  window.addEventListener("keydown", function (e) {
    if (e.altKey || e.metaKey || e.ctrlKey) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp" ||
        e.key === "PageDown" || e.key === "PageUp" ||
        e.key === "Home" || e.key === "End" || e.key === " ") holdFollow();
  });

  function needsTypedAudio() {
    return /Firefox\//.test(navigator.userAgent);
  }

  function fetchTypedAudio(ctx, done) {
    var type = AUDIO_FORMAT === "m4a" ? "audio/mp4" : "audio/ogg";
    var url = AUDIO_CORS + ctx.work + "/" + ctx.chapter + "." + AUDIO_FORMAT;
    try {
      fetch(url, { mode: "cors" })
        .then(function (r) {
          if (!r.ok) throw new Error("status");
          return r.arrayBuffer();
        })
        .then(function (buf) {
          done(URL.createObjectURL(new Blob([buf], { type: type })));
        })
        .catch(function () { done(null); });
    } catch (e) { done(null); }
  }

  function audioPlayFrom(i) {
    var a = audioElement(), items = nar.items;
    if (!items.length) return;

    nar.at = Math.max(0, Math.min(i, items.length - 1));
    nar.playing = true;
    aud.waiting = 0;
    // The playhead is being put somewhere else, so whatever rest was owed
    // where it used to be is not owed here.
    aud.rested = -1;

    var direct = AUDIO_BASE + nar.ctx.work + "/" + nar.ctx.chapter +
              "." + AUDIO_FORMAT;
    var key = chapterKey(nar.ctx);

    function arm(url) {
      if (a.getAttribute("src") !== url) {
        if (aud.blobUrl && aud.blobUrl !== url) {
          URL.revokeObjectURL(aud.blobUrl);
          aud.blobUrl = null;
          aud.blobFor = null;
        }
        if (url.indexOf("blob:") === 0) {
          aud.blobUrl = url;
          aud.blobFor = key;
        }
        a.setAttribute("src", url);
        a.load();
      }
      a.playbackRate = store.get("listen-rate", 1);

      // A seek before the file has any duration is discarded, so it waits for
      // as much metadata as a seek needs rather than for the whole file.
      var target = seekTarget(items[nar.at]);
      function go() {
        try { a.currentTime = target; } catch (e) { /* seek when it can */ }
        var playing = a.play();
        if (playing && playing.catch) {
          playing.catch(function () {
            if (aud.loadingBlob) return;
            fallBackToDevice("The recording could not be played — using this " +
                             "device's own voice instead.");
          });
        }
      }
      if (a.readyState >= 1 && a.getAttribute("src") === url) go();
      else a.addEventListener("loadedmetadata", go, { once: true });
    }

    if (needsTypedAudio()) {
      if (aud.blobFor === key && aud.blobUrl) {
        arm(aud.blobUrl);
      } else {
        var gen = ++aud.blobGen;
        aud.loadingBlob = true;
        fetchTypedAudio(nar.ctx, function (blobUrl) {
          if (gen !== aud.blobGen) {
            if (blobUrl) URL.revokeObjectURL(blobUrl);
            return;
          }
          aud.loadingBlob = false;
          if (!nar.playing || !usingAudio()) {
            if (blobUrl) URL.revokeObjectURL(blobUrl);
            return;
          }
          if (!blobUrl) {
            fallBackToDevice("The recording could not be played — using this " +
                             "device's own voice instead.");
            return;
          }
          arm(blobUrl);
        });
      }
    } else {
      aud.loadingBlob = false;
      arm(direct);
    }

    mark(items[nar.at]);
    updatePlayer();
  }

  /* Any failure on the recorded side is answered by the engine that needs
     nothing: rebuild the queue the device engine expects and carry on from
     the verse being read, rather than stopping on an error the reader can do
     nothing about. */
  function fallBackToDevice(message) {
    var verse = nar.items[nar.at] ? nar.items[nar.at].verse : null;
    if (aud.el) aud.el.pause();
    aud.waiting = 0;
    nar.engine = "device";
    aud.failedHere = true;

    if (!SPEECH_OK) { stopListening(message); return; }

    nar.items = buildItems(nar.passages, maxChars(store.get("listen-rate", 1)));
    var at = 0;
    for (var i = 0; i < nar.items.length; i++) {
      if (nar.items[i].verse === verse) { at = i; break; }
    }
    if (player) fillVoices();
    announce(message);
    if (nar.playing) speakFrom(at);
    else { nar.at = at; updatePlayer(); }
  }

  /* Changing voice mid-chapter changes which engine is reading, and the two
     count their position differently — the device engine in utterance-sized
     pieces, the recording in verses. So the place is carried across as the
     verse it is, the way rebuildQueue() carries it across a change of speed,
     and not as an index into a list that is about to be replaced. */
  function switchEngine(toRecorded) {
    var was = nar.items[nar.at];
    var verse = was ? was.verse : null;
    var playing = nar.playing;

    function settle(items, engine) {
      nar.engine = engine;
      nar.items = items;
      var at = 0;
      for (var i = 0; i < items.length; i++) {
        if (items[i].verse === verse) { at = i; break; }
      }
      nar.at = at;
      if (playing) speakFrom(at);
      else { if (items[at]) mark(items[at]); updatePlayer(); }
    }

    if (!toRecorded) {
      if (aud.el) { aud.el.pause(); aud.waiting = 0; }
      if (!SPEECH_OK) { stopListening(null); return; }
      settle(buildItems(nar.passages, maxChars(store.get("listen-rate", 1))),
             "device");
      if (!playing) previewVoice();   // picked while stopped: let it be heard
      return;
    }

    if (!nar.ctx) return;
    loadAudioIndex(nar.ctx, function (index) {
      if (!index) {
        /* This chapter has no offsets. That is a fact about the chapter, not
           about the reader's voice, so it is not written down as a choice:
           doing so turned one unrecorded chapter into a permanent switch to
           the device engine for every other chapter too. */
        nar.engine = "device";
        if (player) fillVoices();
        announce("There is no recording of this chapter — it is read by " +
                 "this device's own voice.");
        return;
      }
      var items = buildAudioItems(nar.passages, index);
      if (!items.length) { nar.engine = "device"; return; }
      if (playing && SPEECH_OK) speech.cancel();
      settle(items, "recorded");
    });
  }

  /* ---------------- the narrator ---------------- */

  var HIGHLIGHT_OK = !!(window.CSS && CSS.highlights &&
                        typeof window.Highlight === "function");

  var nar = {
    items: [],      // one utterance-sized piece each
    passages: [],   // what they were cut from, for when the speed changes
    at: 0,
    ctx: null,      // which chapter these belong to
    on: false,      // the player is open
    playing: false,
    utter: null,
    gen: 0,         // cancels stale onend/onerror from a discarded utterance
    resumeChapter: null,  // set when auto-advancing into the next chapter
    sleepAt: 0,
    stopAtEnd: false,
    pendingResumeAt: 0,
    blocked: null,  // the engine has already told us it cannot speak
    engine: "device"  // "device" is speechSynthesis, "recorded" is the files

  };

  function reducedMotion() {
    return window.matchMedia &&
           window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  function clearWordHighlight() {
    if (HIGHLIGHT_OK) CSS.highlights.delete("book-speaking");
  }

  function clearMarks() {
    var prev = document.querySelector(".is-speaking");
    if (prev) prev.classList.remove("is-speaking");
    clearWordHighlight();
  }

  /* Build the speakable queue from what was actually rendered, so the thing
     being highlighted is the thing on the page rather than a second copy of
     the text held somewhere else. */
  function buildItems(passages, limit) {
    var items = [];
    passages.forEach(function (p, pi) {
      chunk(p.text, limit).forEach(function (c) {
        items.push({
          el: p.el, node: p.node, start: c.start, text: c.text,
          verse: p.verse, unit: p.unit, ordinal: pi + 1
        });
      });
    });
    return items;
  }

  function rebuildQueue() {
    if (!nar.passages || !nar.passages.length) return;
    var here = nar.items[nar.at];
    nar.items = buildItems(nar.passages, maxChars(store.get("listen-rate", 1)));
    if (!here) { nar.at = Math.min(nar.at, nar.items.length - 1); return; }
    var best = 0;
    for (var i = 0; i < nar.items.length; i++) {
      var it = nar.items[i];
      if (it.el !== here.el) continue;
      if (it.start <= here.start) best = i;
      else break;
    }
    nar.at = best;
  }

  function minutesLeft() {
    // The recording knows exactly how long it is, so there is nothing to
    // estimate: the arithmetic below exists only because an engine speaking
    // live cannot be asked.
    if (usingAudio() && aud.index) {
      var played = aud.el ? aud.el.currentTime : 0;
      var rate = store.get("listen-rate", 1) || 1;
      return Math.max(0, (aud.index.d - played) / rate) / 60;
    }

    var chars = 0, rest = 0;
    for (var i = nar.at; i < nar.items.length; i++) {
      chars += nar.items[i].text.length;
      rest += restAfter(nar.items[i], nar.items[i + 1]);
    }
    var speaking = chars / (15 * (store.get("listen-rate", 1) || 1));
    return (speaking + rest / 1000) / 60;
  }

  function timeLabel(min) {
    if (min < 1) return "under a minute left";
    if (min < 60) return Math.round(min) + " min left";
    var h = Math.floor(min / 60);
    return h + " h " + Math.round(min - h * 60) + " min left";
  }

  function itemLabel(item) {
    if (!item) return "";
    if (item.unit === "heading") return "Heading";
    if (item.verse) return "Verse " + item.verse;
    return titleCase(item.unit || "paragraph") + " " + item.ordinal;
  }

  var PACE = {
    natural:    { rest: 1,   line: 1,   label: "Pace: natural" },
    measured:   { rest: 1.8, line: 2.2, label: "Measured" },
    liturgical: { rest: 3,   line: 4,   label: "Liturgical" }
  };

  function pace() {
    return PACE[store.get("listen-pace", "natural")] || PACE.natural;
  }

  function restAfter(item, next) {
    if (!next) return 0;
    var p = pace();
    if (item.unit === "heading") return Math.round(550 * p.rest);
    var ends = /[.!?]["'’”)\]]?\s*$/.test(item.text);
    var moved = next.verse !== item.verse || next.el !== item.el;

    /* At a slower pace the break between verses is the break between lines
       and takes the longer silence. A sentence broken only for the engine's
       length limit still takes none, at any pace, or the words come apart. */
    if (!ends && !moved) return 0;
    if (moved) return Math.round(260 * p.line);
    return Math.round(170 * p.rest);
  }

  function speakFrom(i) {
    // The recorded voice is a file with a playhead rather than a queue of
    // utterances, so it takes the whole transport rather than one piece.
    if (usingAudio()) { nar.gen++; audioPlayFrom(i); return; }
    if (!SPEECH_OK) return;
    nar.gen++;
    var gen = nar.gen;
    speech.cancel();
    nar.at = Math.max(0, Math.min(i, nar.items.length - 1));
    nar.playing = true;
    // Chrome can swallow a speak() issued in the same tick as the cancel()
    // before it; a beat of daylight between the two is the usual remedy.
    setTimeout(function () { step(gen); }, 60);
  }

  function step(gen) {
    if (gen !== nar.gen) return;

    if (nar.sleepAt && Date.now() > nar.sleepAt) {
      stopListening("Listening stopped — sleep timer.");
      return;
    }

    var item = nar.items[nar.at];
    if (!item) { chapterFinished(); return; }

    // A piece that is nothing but editorial marks has nothing to say, and
    // an empty utterance makes several engines report a failure.
    var said = speakable(item.text);
    if (!/\S/.test(said)) { nar.at++; step(gen); return; }

    mark(item);

    var u = new SpeechSynthesisUtterance(said);
    var v = chosenVoice();
    if (v) { u.voice = v; u.lang = v.lang; }
    u.rate = store.get("listen-rate", 1);
    u.pitch = 1;

    // Some engines neither speak nor report a failure. Nothing having
    // happened several seconds after asking is itself the answer.
    var watchdog = setTimeout(function () {
      if (gen === nar.gen && nar.playing) listenUnavailable(NO_VOICE);
    }, 5000);

    u.onstart = function () { clearTimeout(watchdog); };
    u.onboundary = function (e) {
      clearTimeout(watchdog);
      if (gen !== nar.gen || !HIGHLIGHT_OK) return;
      if (e.name && e.name !== "word") return;
      highlightWord(item, e.charIndex, e.charLength);
    };
    u.onend = function () {
      clearTimeout(watchdog);
      if (gen !== nar.gen) return;
      nar.at++;
      var rest = restAfter(item, nar.items[nar.at]);
      if (!rest) { step(gen); return; }
      setTimeout(function () { if (gen === nar.gen) step(gen); }, rest);
    };
    u.onerror = function (e) {
      if (gen !== nar.gen) return;
      clearTimeout(watchdog);
      // "interrupted" and "canceled" are what a deliberate stop looks like.
      if (e.error === "interrupted" || e.error === "canceled") return;
      if (e.error === "synthesis-failed" || e.error === "synthesis-unavailable" ||
          e.error === "language-unavailable" || e.error === "voice-unavailable" ||
          !voices.length) {
        listenUnavailable(NO_VOICE);
        return;
      }
      stopListening("Listening stopped — the voice reported an error.");
    };

    nar.utter = u;
    speech.speak(u);
    updatePlayer();
  }

  function highlightWord(item, charIndex, charLength) {
    if (typeof charIndex !== "number" || !item.node) return;
    var len = charLength;
    if (!len) {
      var m = /^\S+/.exec(item.text.slice(charIndex));
      len = m ? m[0].length : 0;
    }
    if (!len) return;
    var a = item.start + charIndex;
    var b = a + len;
    var max = item.node.length;
    if (a >= max) return;
    if (b > max) b = max;
    try {
      var r = document.createRange();
      r.setStart(item.node, a);
      r.setEnd(item.node, b);
      CSS.highlights.set("book-speaking", new Highlight(r));
    } catch (e) { /* the chapter was re-rendered underneath us */ }
  }

  function mark(item) {
    clearMarks();
    if (!item.el || !item.el.isConnected) return;
    item.el.classList.add("is-speaking");

    var box = item.el.getBoundingClientRect();
    var margin = Math.min(160, window.innerHeight * 0.2);
    /* The recording has a clock, so followReading() places the line.
       scrollIntoView here would drop it in the centre and then fight
       that placement on the next tick. The device voice has no clock,
       so it still brings the verse back when it has left the window. */
    if (!usingAudio() &&
        (box.top < margin || box.bottom > window.innerHeight - margin)) {
      item.el.scrollIntoView({
        block: "center",
        behavior: reducedMotion() ? "auto" : "smooth"
      });
    }

    if (nar.ctx) {
      store.set("listen-at", {
        work: nar.ctx.work, chapter: nar.ctx.chapter, at: nar.at
      });
    }
  }

  function chapterFinished() {
    clearMarks();
    var ctx = nar.ctx;
    store.set("listen-at", null);

    if (nar.stopAtEnd) {
      nar.stopAtEnd = false;
      stopListening("Listening stopped — end of chapter.");
      return;
    }
    if (store.get("listen-continue", true) && ctx) {
      var sameBook = ctx.next != null;
      var target = sameBook
        ? ctx.work + "/" + ctx.next
        : (ctx.nextWork
            ? ctx.nextWork.id + "/" + (ctx.nextWork.chapter || 0)
            : null);
      if (target) {
        // Carry the intent across the route change; viewRead picks it up once
        // the next chapter has rendered and starts it from the top.
        nar.resumeChapter = target;
        nar.playing = false;
        updatePlayer();
        if (!sameBook) announce("Continuing into " + titleCase(ctx.nextWork.title));
        location.hash = "#/read/" + target;
        return;
      }
    }
    nar.playing = false;
    updatePlayer();
    announce("Finished reading " + (ctx ? ctx.label : "the chapter"));
  }

  /* Having the API is not having a voice. Plenty of desktops -- any Linux
     without speech-dispatcher, some locked-down Windows builds -- expose
     speechSynthesis and then fail the moment you ask it to say something.
     The engine's report of that has to reach the person who pressed the
     button, not just the live region. */
  function listenUnavailable(message) {
    nar.blocked = message;
    stopListening(null);
    document.querySelectorAll("[data-listen]").forEach(function (b) {
      markUnavailable(b);
    });
    announce(message);
  }

  function markUnavailable(button) {
    button.disabled = true;
    button.textContent = "▶ Listen";
    button.title = nar.blocked;
    button.setAttribute("aria-disabled", "true");
    button.setAttribute("aria-pressed", "false");

    var controls = button.parentNode;
    if (!controls || controls.parentNode.querySelector(".listen-note")) return;
    controls.parentNode.insertBefore(
      el("p", { class: "listen-note", role: "note", text: nar.blocked }),
      controls.nextSibling
    );
  }

  function stopListening(message) {
    nar.gen++;
    nar.playing = false;
    nar.on = false;
    nar.resumeChapter = null;
    nar.sleepAt = 0;
    nar.stopAtEnd = false;
    if (SPEECH_OK) speech.cancel();
    if (aud.el) { aud.el.pause(); aud.waiting = 0; }
    clearMarks();
    // The position is deliberately left behind: stopping is not finishing,
    // and reopening the chapter should offer the spot back.
    if (player) player.hidden = true;
    document.body.classList.remove("listening");
    syncListenButtons();
    if (message) announce(message);
  }

  function pauseListening() {
    if (!nar.playing) return;
    nar.gen++;
    nar.playing = false;
    if (usingAudio()) {
      // A file pauses where it is and resumes there, which is what an
      // audio element is for; nothing has to be restarted.
      aud.waiting = 0;
      if (aud.el) aud.el.pause();
    } else {
      // Pause is unreliable on some Android engines, so the position is kept
      // and the piece restarted on resume rather than trusted to the queue.
      speech.cancel();
    }
    clearWordHighlight();
    updatePlayer();
    syncListenButtons();
  }

  function resumeListening() {
    if (!nar.on || !nar.items.length) return;
    if (usingAudio() && aud.el && aud.el.getAttribute("src")) {
      // Carry on from where the playhead stopped, rather than from the top
      // of the verse it stopped inside: seeking back would make pause and
      // play repeat a line every time.
      nar.gen++;
      nar.playing = true;
      aud.el.playbackRate = store.get("listen-rate", 1);
      aud.el.play();
      updatePlayer();
      syncListenButtons();
      return;
    }
    speakFrom(nar.at);
    syncListenButtons();
  }

  function jump(delta) {
    if (!nar.on || !nar.items.length) return;
    var target = nar.at + delta;
    // Back-arrow within a long passage restarts it, as a player would.
    if (delta < 0 && nar.items[nar.at] && nar.items[nar.at].verse) {
      var here = nar.items[nar.at].verse;
      while (target > 0 && nar.items[target] && nar.items[target].verse === here) target--;
    }
    if (target < 0) target = 0;
    if (target >= nar.items.length) { chapterFinished(); return; }
    if (nar.playing) speakFrom(target);
    else { nar.at = target; mark(nar.items[target]); updatePlayer(); }
  }

  /* ---------------- the player ---------------- */

  var player = null, playBtn = null, whereEl = null, unitEl = null,
      barEl = null, voiceSel = null, hintEl = null,
      optsEl = null, moreBtn = null, seekEl = null, foldBtn = null;

  /* Folding is a property of the bar, not of the reading, so it is applied
     wherever the bar is next drawn as well as when the button is pressed. */
  function setFolded(on) {
    if (!player) return;
    player.classList.toggle("is-folded", on);
    if (on && optsEl && !optsEl.hidden) {
      // A drawer left open under a folded bar is a hidden control.
      optsEl.hidden = true;
      player.classList.remove("is-open");
      if (moreBtn) moreBtn.setAttribute("aria-expanded", "false");
    }
    if (foldBtn) {
      foldBtn.innerHTML = on ? UNFOLD : FOLD;
      foldBtn.setAttribute("aria-expanded", on ? "false" : "true");
      foldBtn.setAttribute("aria-label",
        on ? "Show the player controls" : "Hide the player controls");
      foldBtn.title = on ? "Show the controls"
                         : "Hide the controls, keep reading aloud";
    }
    store.set("player-folded", on);
    sizePlayer();
  }

  function icon(body) {
    return '<svg class="i" viewBox="0 0 24 24" aria-hidden="true" ' +
           'focusable="false">' + body + '</svg>';
  }
  var PLAY  = icon('<path d="M8 5.5v13l11-6.5z" fill="currentColor"/>');
  var PAUSE = icon('<path d="M9 5.5h2.6v13H9zm5.4 0H17v13h-2.6z" fill="currentColor"/>');
  var PREV  = icon('<path d="M8 6v12M18.5 6.5v11L10 12z" fill="none" ' +
                   'stroke="currentColor" stroke-width="2" ' +
                   'stroke-linecap="round" stroke-linejoin="round"/>');
  var NEXT  = icon('<path d="M16 6v12M5.5 6.5v11L14 12z" fill="none" ' +
                   'stroke="currentColor" stroke-width="2" ' +
                   'stroke-linecap="round" stroke-linejoin="round"/>');
  var CLOSE = icon('<path d="M6.5 6.5l11 11m0-11l-11 11" fill="none" ' +
                   'stroke="currentColor" stroke-width="2" ' +
                   'stroke-linecap="round"/>');
  var REPEAT = icon('<path d="M17 3.5l3 3-3 3M7 20.5l-3-3 3-3" fill="none" ' +
                    'stroke="currentColor" stroke-width="2" ' +
                    'stroke-linecap="round" stroke-linejoin="round"/>' +
                    '<path d="M20 6.5H8a4 4 0 0 0-4 4v1m0 6h12a4 4 0 0 0 4-4v-1" ' +
                    'fill="none" stroke="currentColor" stroke-width="2" ' +
                    'stroke-linecap="round"/>');
  /* Chevrons for folding the bar away and bringing it back. Down is "get out
     of the way", up is "come back", which is the way every media bar that
     does this reads. */
  var FOLD  = icon('<path d="M6 9.5l6 6 6-6" fill="none" stroke="currentColor" ' +
                   'stroke-width="2" stroke-linecap="round" ' +
                   'stroke-linejoin="round"/>');
  var UNFOLD = icon('<path d="M6 14.5l6-6 6 6" fill="none" stroke="currentColor" ' +
                    'stroke-width="2" stroke-linecap="round" ' +
                    'stroke-linejoin="round"/>');
  var GEAR  = icon('<circle cx="12" cy="12" r="3.2" fill="none" ' +
                   'stroke="currentColor" stroke-width="2"/>' +
                   '<path d="M12 2.8v2.4M12 18.8v2.4M21.2 12h-2.4M5.2 12H2.8' +
                   'M18.5 5.5l-1.7 1.7M7.2 16.8l-1.7 1.7M18.5 18.5l-1.7-1.7' +
                   'M7.2 7.2L5.5 5.5" fill="none" stroke="currentColor" ' +
                   'stroke-width="2" stroke-linecap="round"/>');
  var TRY   = icon('<path d="M9 18V6.5l9-1.8V16" fill="none" ' +
                   'stroke="currentColor" stroke-width="2" ' +
                   'stroke-linecap="round" stroke-linejoin="round"/>' +
                   '<circle cx="6.8" cy="18" r="2.6" fill="none" ' +
                   'stroke="currentColor" stroke-width="2"/>' +
                   '<circle cx="15.8" cy="16" r="2.6" fill="none" ' +
                   'stroke="currentColor" stroke-width="2"/>');

  function option(value, label, selected) {
    return el("option", { value: value, selected: selected ? true : null, text: label });
  }

  var displayNames = null;
  function langLabel(tag) {
    var t = (tag || "").replace("_", "-");
    try {
      if (displayNames === null && window.Intl && Intl.DisplayNames) {
        displayNames = new Intl.DisplayNames([navigator.language || "en"],
                                             { type: "language" });
      }
      if (displayNames) return displayNames.of(t) || t;
    } catch (e) { displayNames = false; }
    return t;
  }

  /* "Microsoft Aria Online (Natural) - English (United States)" names the
     language twice and the second half is the browser's doing, not the
     voice's; it comes off, and the language goes back on cleanly. */
  function voiceLabel(v) {
    var name = String(v.name || "Voice").replace(/\s+[-–]\s+[^-–]*\(.*\)\s*$/, "").trim();
    var label = (name || "Voice") + " · " + langLabel(v.lang);
    // Apple ships several voices under one name and tells them apart only in
    // the identifier, so the drawer would otherwise show the same word twice
    // with no way to know which is the one worth having.
    var grade = APPLE_BETTER.exec(v.voiceURI || "") ||
                APPLE_COMPACT.exec(v.voiceURI || "");
    if (grade) label += " · " + titleCase(grade[0].toLowerCase());
    return label;
  }

  var TIERS = ["Best on this device", "Other voices",
               "Novelty, legacy and other languages"];

  function fillVoices() {
    if (!voiceSel) return;
    var want = chosenVoice();
    /* null is the recording now (audioWanted), so the row is shown as the
       chosen one when nothing has been chosen -- otherwise the drawer says
       a device voice is selected while the recording is what plays. */
    var saved = store.get("listen-voice", null);
    var recorded = saved === "recorded" ||
                   (saved === null && AUDIO_OK && audioItem.state !== "absent");
    voiceSel.innerHTML = "";

    /* First, and offered to everyone rather than only to the devices with
       nothing good on them. The scoring below can put the best voice on this
       machine at the top of the list and it is still the operating system's
       voice; this one is the same reading everywhere, and on the phones the
       drawer has least to offer it is the only good answer there is. */
    /* Offered while the answer is still "unknown" -- hiding a working voice
       because a request is in flight is the worse of the two mistakes, and
       the drawer refills itself the moment the probe comes back. */
    if (AUDIO_OK && audioItem.state !== "absent") {
      var read = el("optgroup", { label: "Read aloud" });
      read.appendChild(option("recorded", "Recorded reading", recorded));
      voiceSel.appendChild(read);
    }

    if (!voices.length) {
      voiceSel.appendChild(option("", "Default voice", !recorded));
      updateHint();
      return;
    }
    var groups = [null, null, null];
    voices.forEach(function (v) {
      var t = voiceTier(v);
      if (!groups[t]) groups[t] = el("optgroup", { label: TIERS[t] });
      groups[t].appendChild(option(v.voiceURI, voiceLabel(v),
                                   !recorded && !!want &&
                                   v.voiceURI === want.voiceURI));
    });
    groups.forEach(function (g) { if (g) voiceSel.appendChild(g); });
    // chosenVoice() always names a device voice, because that is what it is
    // for; letting it set the value here would undo the recorded choice
    // every time the drawer was refilled.
    if (recorded) voiceSel.value = "recorded";
    else if (want) voiceSel.value = want.voiceURI;
    updateHint();
  }

  /* Nothing a web page can do will make eSpeak sound like a person: the audio
     belongs to the operating system, not to the site. When the drawer holds
     nothing better than a relic, saying where better voices come from is more
     use to the reader than letting them conclude the site is broken. */
  var VOICE_HELP = [
    ["iPhone and iPad", "Settings › Accessibility › Spoken Content › Voices › " +
     "English — pick a voice and download the Enhanced or Premium one. The " +
     "stock voices are the compact set, and they are the thin ones."],
    ["macOS", "System Settings › Accessibility › Spoken Content › System voice › " +
     "Manage Voices, where the Enhanced and Premium downloads are."],
    ["Windows", "Settings › Time & language › Speech › Manage voices, and the " +
     "Natural voices in Narrator's settings."],
    ["Android", "Settings › Accessibility › Text-to-speech output › " +
     "install voice data."],
    ["Linux", "install a neural engine such as Piper, or speech-dispatcher " +
     "with a better module than eSpeak."]
  ];

  function bestIsPoor() {
    if (!voices.length) return false;
    for (var i = 0; i < voices.length; i++) {
      if (voiceTier(voices[i]) === 0) return false;
    }
    return true;
  }

  /* A title attribute is a tooltip, and a tooltip on a phone is nothing at
     all — which is where this matters most. So it opens instead. */
  function buildHint() {
    var box = el("details", { class: "player-hint", hidden: true }, [
      el("summary", { text:
        "No high-quality voice is installed on this device — better ones are " +
        "a free download. How ›" })
    ]);
    VOICE_HELP.forEach(function (row) {
      box.appendChild(el("p", {}, [
        el("strong", { text: row[0] + ": " }), row[1]
      ]));
    });
    return box;
  }

  function updateHint() {
    if (!hintEl) return;
    hintEl.hidden = !bestIsPoor();
  }

  /* Only the person listening can say whether a voice is bearable, and a
     chapter is a long way to find out, so the drawer comes with a sentence
     to try one on. */
  var SAMPLE = "In the beginning, God created the heavens and the earth.";

  function previewVoice() {
    // The recorded reading has no sample to try: it is one voice, and the
    // way to hear it is to press play.
    if (audioWanted()) { announce("The recorded reading starts on play."); return; }
    if (!SPEECH_OK) return;
    if (nar.playing) pauseListening();
    nar.gen++;
    speech.cancel();
    var u = new SpeechSynthesisUtterance(SAMPLE);
    var v = chosenVoice();
    if (v) { u.voice = v; u.lang = v.lang; }
    u.rate = store.get("listen-rate", 1);
    u.pitch = 1;
    // The same beat of daylight after a cancel() that the narration needs.
    setTimeout(function () { speech.speak(u); }, 60);
  }

  function buildPlayer() {
    playBtn = el("button", {
      class: "player-btn player-play", "aria-label": "Pause reading",
      html: PAUSE, onclick: function () {
        if (nar.playing) pauseListening(); else resumeListening();
      }
    });

    whereEl = el("strong", { class: "player-where" });
    unitEl = el("span", { class: "player-unit" });
    barEl = el("i");

    var rate = el("select", {
      "aria-label": "Reading speed",
      onchange: function (e) {
        store.set("listen-rate", parseFloat(e.target.value));
        if (usingAudio()) {
          // A recording changes speed where it stands. Browsers time-stretch
          // playbackRate without shifting pitch, so there is no queue to cut
          // and nothing to restart -- the sentence being read keeps going,
          // faster.
          if (aud.el) aud.el.playbackRate = store.get("listen-rate", 1);
          updatePlayer();
          return;
        }
        // The speed decides how long a piece may be as well as how fast it
        // is read, so the queue is cut again before anything is spoken.
        rebuildQueue();
        if (nar.playing) speakFrom(nar.at);   // rate only applies to a new utterance
        else updatePlayer();
      }
    });
    var current = store.get("listen-rate", 1);
    [0.7, 0.85, 1, 1.15, 1.3, 1.5, 1.75, 2].forEach(function (r) {
      rate.appendChild(option(String(r), r + "×", Math.abs(r - current) < 0.001));
    });

    voiceSel = el("select", {
      "aria-label": "Voice",
      onchange: function (e) {
        /* "device" rather than null for the default-voice row: null means
           the recording, so writing it here would ignore the choice just
           made and hand back the voice being switched away from. */
        store.set("listen-voice", e.target.value || "device");
        switchEngine(e.target.value === "recorded");
      }
    });
    hintEl = buildHint();
    fillVoices();

    var tryIt = el("button", {
      class: "player-btn player-try", html: TRY,
      "aria-label": "Hear this voice", title: "Hear this voice",
      onclick: function () { previewVoice(); }
    });

    var paceSel = el("select", {
      "aria-label": "Pace",
      title: "How long the silences are. Slower suits verse, where the line " +
             "is the unit and the pause after it is part of it.",
      onchange: function (e) {
        store.set("listen-pace", e.target.value);
        announce(e.target.value === "natural"
          ? "Natural pace" : PACE[e.target.value].label + " pace");
      }
    });
    var nowPace = store.get("listen-pace", "natural");
    ["natural", "measured", "liturgical"].forEach(function (k) {
      paceSel.appendChild(option(k, PACE[k].label, k === nowPace));
    });

    var sleep = el("select", {
      "aria-label": "Sleep timer",
      onchange: function (e) {
        var v = e.target.value;
        nar.stopAtEnd = v === "chapter";
        nar.sleepAt = /^\d+$/.test(v) && +v > 0 ? Date.now() + (+v) * 60000 : 0;
        announce(v === "off" ? "Sleep timer off"
               : v === "chapter" ? "Stopping at the end of this chapter"
               : "Stopping in " + v + " minutes");
      }
    });
    [["off", "Sleep: off"], ["10", "10 min"], ["20", "20 min"], ["30", "30 min"],
     ["45", "45 min"], ["60", "60 min"], ["chapter", "End of chapter"]
    ].forEach(function (o) { sleep.appendChild(option(o[0], o[1], o[0] === "off")); });

    var cont = el("button", {
      class: "player-btn player-cont",
      "aria-pressed": store.get("listen-continue", true) ? "true" : "false",
      title: "Keep going into the next chapter",
      html: REPEAT,
      "aria-label": "Continue into the next chapter",
      onclick: function (e) {
        var now = !store.get("listen-continue", true);
        store.set("listen-continue", now);
        e.currentTarget.setAttribute("aria-pressed", now ? "true" : "false");
        announce(now ? "Will continue into the next chapter"
                     : "Will stop at the end of this chapter");
      }
    });

    optsEl = el("div", {
      class: "player-drawer", id: "player-drawer", hidden: true
    }, [
      el("div", { class: "player-opts" }, [
        settingRow("Speed", rate),
        settingRow("Pace", paceSel),
        settingRow("Voice", voiceSel, tryIt),
        settingRow("Sleep", sleep)
      ]),
      hintEl
    ]);

    moreBtn = el("button", {
      class: "player-btn player-more", "aria-label": "Playback settings",
      title: "Speed, pace, voice and sleep timer",
      "aria-expanded": "false", "aria-controls": "player-drawer",
      html: GEAR,
      onclick: function () {
        var open = optsEl.hidden;
        optsEl.hidden = !open;
        moreBtn.setAttribute("aria-expanded", open ? "true" : "false");
        player.classList.toggle("is-open", open);
        sizePlayer();
      }
    });

    foldBtn = el("button", {
      class: "player-btn player-fold",
      "aria-label": "Hide the player controls",
      title: "Hide the controls, keep reading aloud",
      "aria-expanded": "true",
      html: FOLD,
      onclick: function () { setFolded(!player.classList.contains("is-folded")); }
    });

    seekEl = el("input", {
      type: "range", class: "player-seek", min: "0", max: "100", value: "0",
      step: "1", "aria-label": "Position in the chapter",
      oninput: function (e) {
        var v = parseInt(e.target.value, 10);
        e.target.style.setProperty("--seek", String(v));
        scrubTo(v);
      }
    });

    player = el("div", {
      class: "player", role: "region", "aria-label": "Read aloud", hidden: true
    }, [
      el("div", { class: "player-bar" }, [barEl]),
      el("div", { class: "player-line" }, [
        playBtn,
        el("div", { class: "player-pos" }, [whereEl, unitEl]),
        el("div", { class: "player-transport" }, [
          el("button", {
            class: "player-btn", "aria-label": "Back one verse",
            title: "Back one verse", html: PREV,
            onclick: function () { jump(-1); }
          }),
          el("button", {
            class: "player-btn", "aria-label": "Forward one verse",
            title: "Forward one verse", html: NEXT,
            onclick: function () { jump(1); }
          }),
          cont,
          moreBtn,
          foldBtn,
          el("button", {
            class: "player-btn player-close", "aria-label": "Stop reading aloud",
            title: "Stop reading aloud", html: CLOSE,
            onclick: function () { stopListening("Stopped reading aloud"); }
          })
        ])
      ]),
      el("div", { class: "player-line player-scrub" }, [seekEl]),
      optsEl
    ]);
    document.body.appendChild(player);
  }

  /* A label beside its control, so the drawer reads as settings rather than
     as a row of unlabelled selects guessing at their own purpose. The select
     already carries the aria-label; this is the visible half of it. */
  function settingRow(label, control, extra) {
    var id = "pset-" + label.toLowerCase();
    control.id = id;
    return el("div", { class: "player-set" }, [
      el("label", { class: "player-set-label", for: id, text: label }),
      el("div", { class: "player-set-control" }, [control, extra || null])
    ]);
  }

  /* Dragging the progress line moves by verse, because a verse is what this
     player counts in: the recording seeks to one and the device engine has
     nothing finer than the piece it is speaking. */
  function scrubTo(pct) {
    if (!nar.on || !nar.items.length) return;
    var target = Math.round((pct / 100) * (nar.items.length - 1));
    target = Math.max(0, Math.min(target, nar.items.length - 1));
    if (target === nar.at) return;
    jump(target - nar.at);
  }

  /* The page gives back the inch the player covers, and the player is not
     always the same height: the hint doubles it, and on a narrow phone the
     options wrap. So it is measured rather than guessed at. */
  function sizePlayer() {
    if (!player || player.hidden) return;
    document.documentElement.style.setProperty(
      "--player-h", player.offsetHeight + "px");
  }

  function updatePlayer() {
    if (!player) return;
    player.hidden = !nar.on;
    if (!nar.on) return;
    sizePlayer();

    playBtn.innerHTML = nar.playing ? PAUSE : PLAY;
    playBtn.setAttribute("aria-label", nar.playing ? "Pause reading" : "Continue reading");

    var item = nar.items[nar.at];
    whereEl.textContent = nar.ctx
      ? titleCase(nar.ctx.workTitle) + " · " + nar.ctx.label : "";
    unitEl.textContent = item
      ? itemLabel(item) + " · " + timeLabel(minutesLeft()) : "";

    var pct = nar.items.length
      ? Math.round((nar.at / nar.items.length) * 100) : 0;
    barEl.style.width = pct + "%";

    /* The slider is not touched while it is being dragged: writing value
       under the thumb fights the drag and snaps it back. */
    if (seekEl && document.activeElement !== seekEl) {
      var span = nar.items.length > 1 ? nar.items.length - 1 : 1;
      var val = Math.round((nar.at / span) * 100);
      seekEl.value = String(val);
      // WebKit paints no progress side of its own, so the filled part is a
      // gradient stop the track reads off this.
      seekEl.style.setProperty("--seek", String(val));
      seekEl.setAttribute("aria-valuetext", item
        ? itemLabel(item) + " of " + nar.items.length : "");
    }
  }

  function syncListenButtons() {
    document.querySelectorAll("[data-listen]").forEach(function (b) {
      if (b.disabled) return;
      var live = nar.on && nar.playing;
      b.setAttribute("aria-pressed", live ? "true" : "false");
      b.textContent = live ? "⏸ Listening" : "▶ Listen";
    });

    /* The verse numbers change what they do while the reading is on, so they
       change what they say. Done here, once per start and stop, rather than
       on every verse: Psalm 119 has 176 of these. */
    var reading = nar.on && nar.ctx &&
                  document.querySelector(".reader [data-verse-label]");
    if (!reading) return;
    var here = location.hash.indexOf("#/read/" + nar.ctx.work + "/" +
                                     nar.ctx.chapter) === 0;
    document.querySelectorAll(".reader .vnum").forEach(function (b) {
      var base = b.getAttribute("data-verse-label") || "";
      b.setAttribute("aria-label", nar.on && here
        ? base + ", read aloud from here"
        : base + ", open verse actions");
    });
  }

  /* The volume's whole argument is that these works are a sequence, so the
     narration follows it: the end of a work runs on into the one that was
     written next, skipping the entries that carry no text of their own. */
  function nextWorkAfter(manifest, workId) {
    var flat = [];
    manifest.sections.forEach(function (sec) {
      sec.works.forEach(function (w) { flat.push(w); });
    });
    var i = -1;
    flat.forEach(function (w, n) { if (i < 0 && w.id === workId) i = n; });
    if (i < 0) return null;
    for (var j = i + 1; j < flat.length; j++) {
      if (flat[j].chapters) return { id: flat[j].id, title: flat[j].title };
    }
    return null;
  }

  /* Called by the reader once a chapter is on the page.

     A device with no speech engine at all used to get no player. It can now
     get the recorded one, which is the case the whole feature is for -- so
     the gate is "some voice is possible", not "this browser can speak". */
  function attachListening(ctx, passages, controls) {
    if ((!SPEECH_OK && !AUDIO_OK) || !passages.length) return;

    nar.passages = passages;
    nar.engine = "device";
    nar.items = SPEECH_OK
      ? buildItems(passages, maxChars(store.get("listen-rate", 1)))
      : [];
    nar.ctx = ctx;
    if (!player) buildPlayer();

    /* Whether this chapter has a reading is a question for the network, so
       the answer arrives after the button does. It only ever swaps the queue
       out from under a chapter that has not started, and a chapter already
       playing on the device engine is left alone. */
    if (audioWanted()) {
      loadAudioIndex(ctx, function (index) {
        if (nar.ctx !== ctx) return;
        var items = index ? buildAudioItems(passages, index) : [];
        if (!items.length) {
          /* Nothing to read with. A device that has no engine of its own was
             relying on this, so it has to be told rather than left with a
             button that does nothing when pressed. */
          if (!SPEECH_OK) {
            listenUnavailable(
              "There is no recording of this chapter, and this device has no " +
              "speech voice of its own to read it with.");
          }
          return;
        }
        if (nar.on && nar.playing) return;
        nar.engine = "recorded";
        nar.items = items;
        if (player) fillVoices();
        updatePlayer();
      });
    }

    var btn = el("button", {
      class: "chip", "data-listen": "1", "aria-pressed": "false",
      text: "▶ Listen",
      title: "Read this chapter aloud with a voice from your device",
      onclick: function () {
        if (nar.on && nar.playing) { pauseListening(); return; }
        if (nar.on && !nar.playing) { resumeListening(); return; }
        startHere(0, true);
      }
    });
    controls.insertBefore(btn, controls.firstChild);
    if (nar.blocked) { markUnavailable(btn); return; }

    var pending = nar.resumeChapter === ctx.work + "/" + ctx.chapter;
    nar.resumeChapter = null;
    if (pending) { startHere(0, false); return; }

    // Opening the chapter you stopped listening in offers that spot back,
    // the same way Resume does for reading.
    var last = store.get("listen-at", null);
    if (last && last.work === ctx.work && last.chapter === ctx.chapter &&
        last.at > 0 && last.at < nar.items.length) {
      nar.pendingResumeAt = last.at;
      btn.textContent = "▶ Resume listening";
      btn.title = "Pick up at " + itemLabel(nar.items[last.at]).toLowerCase();
    }
  }

  function startHere(index, announceIt) {
    if ((!SPEECH_OK && !usingAudio()) || !nar.items.length) return;
    if (index === 0 && nar.pendingResumeAt) {
      index = nar.pendingResumeAt;
      nar.pendingResumeAt = 0;
    }
    nar.on = true;
    if (nar.ctx && navigator.sendBeacon) {
      var lkey = nar.ctx.work + "/" + nar.ctx.chapter;
      if (nar.lastTracked !== lkey) {
        nar.lastTracked = lkey;
        var lsrc = String(nar.ctx.work + "-" + nar.ctx.chapter)
          .toLowerCase().replace(/[^a-z0-9-]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60);
        if (lsrc) {
          try {
            navigator.sendBeacon("/api/event", JSON.stringify({ e: "listen_play", s: lsrc }));
          } catch (_) {}
        }
      }
    }
    if (player) {
      player.hidden = false;
      // Whatever the reader last chose about the bar covering the text.
      setFolded(store.get("player-folded", false));
    }
    document.body.classList.add("listening");
    speakFrom(index);
    syncListenButtons();
    if (announceIt) {
      announce("Reading aloud from " + itemLabel(nar.items[nar.at]).toLowerCase());
    }
  }

  /* Start at a particular verse — used by the verse menu. */
  function listenFromVerse(v) {
    var found = -1;
    nar.items.forEach(function (it, i) {
      if (found < 0 && it.verse === v) found = i;
    });
    if (found < 0) return;
    nar.pendingResumeAt = 0;
    startHere(found, true);
  }

  /* The reader reached a work it has no text for while the narration was on
     its way into it. Say so rather than going quiet with the player up. */
  function listeningDeadEnd() {
    if (!nar.on || !nar.resumeChapter) return;
    stopListening("Listening stopped — there is no text here to read.");
  }

  /* A route change that is not the auto-advance ends the narration: the
     queue points at elements that are about to be thrown away. */
  function listeningPageChange() {
    // Mid auto-advance the queue is about to be replaced by the next
    // chapter's, so leave it in place until that arrives.
    if (nar.on && nar.resumeChapter) {
      nar.gen++;
      if (SPEECH_OK) speech.cancel();
      clearMarks();
      return;
    }
    if (nar.on) stopListening(null);
    // Every item holds a node from a chapter this route change is discarding.
    nar.items = [];
    nar.ctx = null;
  }

  window.addEventListener("resize", function () { sizePlayer(); });

  window.addEventListener("pagehide", function () {
    // Speech outlives the document in several browsers if left running.
    if (SPEECH_OK) speech.cancel();
  });

  /* ================================================================
     ROUTER
     ================================================================ */

  function setNav(route) {
    document.querySelectorAll(".nav a").forEach(function (a) {
      a.removeAttribute("aria-current");
      if (a.getAttribute("data-route") === route) a.setAttribute("aria-current", "page");
    });
  }


  /* Soft live banner: session-dismissible, inside the topbar so phone
     tuck still clears the whole chrome when reading. */
  (function liveBanner() {
    var banner = document.getElementById("live-now");
    if (!banner) return;
    var key = "thebook:live-banner:" + (banner.getAttribute("data-live-key") || "1");
    try {
      if (sessionStorage.getItem(key) === "1") {
        banner.hidden = true;
        return;
      }
    } catch (err) { /* private mode: leave it visible */ }
    // The YouTube stream runs around the clock, so the banner no longer waits
    // for another platform to vouch for it: YouTube always leads. Kick carries
    // the same feed. When Kick's API says it is up, its link is shown and the
    // line is Kick's session title — that is the window actually playing,
    // which is sometimes story order and sometimes written order, and a
    // hardcoded "written order" was lying whenever the window moved. A failure
    // there only leaves the Kick link off and the fallback sentence in place.
    function plainTitle(title) {
      var t = String(title).replace(/\s+/g, " ").trim();
      t = t.replace(/\s*\|\s*24\/7\s*$/i, "");
      if (t.length > 120) t = t.slice(0, 117).replace(/\s+\S*$/, "") + "…";
      return t;
    }
    function setLiveLine(title) {
      var text = banner.querySelector(".live-now-text");
      if (!text || !title) return;
      var strong = document.createElement("strong");
      strong.textContent = "Live now";
      text.textContent = "";
      text.appendChild(strong);
      text.appendChild(document.createTextNode(" — " + title));
    }
    function get(url, ok) {
      if (!window.fetch) return Promise.resolve(false);
      return fetch(url, { cache: "no-store", credentials: "omit" })
        .then(function (r) { return r.ok ? ok(r) : false; })
        .catch(function () { return false; });
    }
    // Deferred past first paint so it stays out of the page's load budget.
    function check() {
      get("https://kick.com/api/v2/channels/jonesproject", function (r) {
        return r.json().then(function (j) {
          var ls = j && j.livestream;
          if (!ls) return false;
          return ls.session_title || true;
        });
      }).then(function (live) {
        var kick = banner.querySelector('[data-live="kick"]');
        if (kick) kick.hidden = !live;
        if (typeof live === "string") setLiveLine(plainTitle(live));
      });
    }
    function later() { setTimeout(check, 4000); }
    if (document.readyState === "complete") later();
    else window.addEventListener("load", later);
    var dismiss = banner.querySelector(".live-now-dismiss");
    if (!dismiss) return;
    dismiss.addEventListener("click", function () {
      banner.hidden = true;
      try { sessionStorage.setItem(key, "1"); } catch (err) {}
    });
  })();

  var topbar = document.querySelector(".topbar");
  var lastY = window.pageYOffset, tucked = false;

  function phone() {
    return window.matchMedia && window.matchMedia("(max-width: 620px)").matches;
  }

  function tuck(on) {
    if (on === tucked) return;
    tucked = on;
    topbar.classList.toggle("tucked", on);
  }

  function onScroll() {
    var y = Math.max(0, window.pageYOffset);
    if (!phone()) { tuck(false); lastY = y; return; }
    // Ignore the small jitter of a finger resting on a scrolling page, and
    // never hide the bar while the top of the page is still in view.
    if (Math.abs(y - lastY) < 8) return;
    tuck(y > lastY && y > 120);
    lastY = y;
  }

  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", function () { if (!phone()) tuck(false); });
  // Tabbing into a hidden bar would move focus to something off-screen.
  topbar.addEventListener("focusin", function () { tuck(false); });

  function route() {
    try {
      var wanted = new URLSearchParams(location.search).get("order");
      if (wanted === "story" || wanted === "written") store.set("reading-order", wanted);
    } catch (err) { /* an old browser with no URLSearchParams keeps the stored order */ }
    flushAll();
    var hash = location.hash.replace(/^#\/?/, "");
    var parts = hash.split("/").filter(function (p) { return p !== ""; });
    var view = parts[0] || "home";

    // Overlays hang off document.body, so they outlive a route change unless
    // closed here. Otherwise a definition opened in Amos follows you to the
    // saved page and sits there.
    closeSheet();
    closeMenu();
    forgetMarks();
    listeningPageChange();
    /* Same reason as the two above: the reading page registers a media-query
       listener to keep the apparatus on the right side of the chapter, and a
       route change replaces the nodes it was holding. Left attached, every
       chapter read in a session would add one more listener rearranging a
       page that is no longer there. */
    forgetApparatus();

    tuck(false);
    lastY = 0;

    main.innerHTML = "";
    main.appendChild(el("p", { class: "loading", text: "Loading…" }));

    getJSON("manifest.json").then(function (manifest) {
      MANIFEST = manifest;
      var node;
      if (view === "read") {
        // Set by viewRead once the chapter is loaded: the title is the
        // chapter, and until the work file arrives nothing here knows it.
        setNav("");
        node = viewRead(manifest, parts[1], parseInt(parts[2] || "0", 10), parts[3]);
        main.innerHTML = "";
        main.appendChild(node);
        window.scrollTo(0, 0);
        return;
      }
      if (view === "search") {
        setNav("search");
        var raw = hash.split("/");
        var q = raw[1] ? decodeURIComponent(raw[1]) : "";
        var scope = raw[2] ? decodeURIComponent(raw[2]) : "";
        setTitle(q ? "Search: " + q : "Search");
        node = viewSearch(manifest, q, scope);
        main.innerHTML = "";
        main.appendChild(node);
        return;
      }
      /* Needs canon.json for the same reason the contents do: half the
         collections it can show are divisions read off that file. */
      if (view === "collection") {
        setNav("contents");
        return getJSON("canon.json").catch(function () { return null; })
          .then(function (canon) {
            var node = viewCollection(manifest, canon, parts[1] || "");
            var h1 = node.querySelector("h1");
            setTitle(h1 ? h1.textContent : "Collection");
            main.innerHTML = "";
            main.appendChild(node);
            window.scrollTo(0, 0);
          });
      }
      if (view === "canons" || view === "contents") {
        setNav(view);
        setTitle(view === "canons" ? "Canons" : "Contents");
        return getJSON("canon.json").then(function (canon) {
          main.innerHTML = "";
          main.appendChild(view === "canons"
            ? viewCanons(manifest, canon)
            : viewContents(manifest, canon));
          window.scrollTo(0, 0);
        });
      }
      if (view === "ask") {
        setNav("threads"); setTitle("Ask a question");
        var askInitial = "";
        if (parts.length > 1) {
          try { askInitial = decodeURIComponent(parts.slice(1).join("/")); } catch (e) { askInitial = parts.slice(1).join("/"); }
        }
        main.innerHTML = ""; main.appendChild(viewQuestionBuilder(manifest, askInitial));
        window.scrollTo(0, 0); return;
      }
      if (view === "my-threads") {
        setNav("threads"); setTitle("My saved Threads");
        main.innerHTML = ""; main.appendChild(viewMyQuestionThreads());
        window.scrollTo(0, 0); return;
      }
      if (view === "my-thread") {
        setNav("threads"); setTitle("My Thread");
        main.innerHTML = ""; main.appendChild(viewMyQuestionThread(parts[1] || ""));
        window.scrollTo(0, 0); return;
      }
      if (view === "threads" || view === "thread") {
        setNav("threads");
        setTitle("Threads");
        return getJSON("threads.json").then(function (threads) {
          if (view === "thread") {
            var one = threads.filter(function (x) { return x.id === parts[1]; })[0];
            setTitle(one ? one.title : "No such thread");
          }
          main.innerHTML = "";
          main.appendChild(view === "thread"
            ? viewThread(threads, parts[1])
            : viewThreads(threads));
          window.scrollTo(0, 0);
        });
      }
      if (view === "timeline") {
        setNav("timeline");
        setTitle("The timeline");
        main.innerHTML = "";
        main.appendChild(viewTimeline(manifest));
        window.scrollTo(0, 0);
        return;
      }
      if (view === "method") {
        setNav("accuracy");
        setTitle("How the dating was decided");
        main.innerHTML = "";
        main.appendChild(viewMethod(manifest));
        window.scrollTo(0, 0);
        return;
      }
      if (view === "diary") {
        setNav("diary");
        setTitle("Diary");
        main.innerHTML = "";
        main.appendChild(viewDiary());
        window.scrollTo(0, 0);
        return;
      }
      if (view === "account") {
        setNav("");
        setTitle("Account");
        return new Promise(function (done) {
          withAccount(function (A) {
            main.innerHTML = "";
            main.appendChild(A
              ? A.view({ el: el, announce: announce })
              : el("div", { class: "wrap" }, [
                  el("h1", { text: "Account" }),
                  el("p", { text: "Accounts need the online site at thebookandme.com. " +
                    "This copy keeps everything in this browser, as it always has." })
                ]));
            window.scrollTo(0, 0);
            done();
          });
        });
      }
      if (view === "saved") {
        setNav("saved");
        setTitle("Saved");
        main.innerHTML = "";
        main.appendChild(viewSaved());
        window.scrollTo(0, 0);
        return;
      }
      if (view === "accuracy") {
        setNav("accuracy");
        setTitle("Accuracy report");
        return Promise.all([getJSON("findings.json"), getJSON("removals.json"),
                            getJSON("splices.json").catch(function () { return []; })])
          .then(function (r) {
            main.innerHTML = "";
            main.appendChild(viewAccuracy(r[0], r[1], r[2]));
            window.scrollTo(0, 0);
          });
      }
      /* Nothing in the bar to mark: the front page's link in it is the
         wordmark on the left, which is where a reader looks for home and is
         the one link present on all 2,710 static pages too. The nav's
         "Timeline" now goes to the axis, which is what it says. */
      setNav("");
      // The front page, and anything that named no route at all: the full
      // title, which is the description of the whole library.
      setTitle("");
      main.innerHTML = "";
      main.appendChild(viewHome(manifest));
      window.scrollTo(0, 0);
    }).catch(function (e) {
      setTitle("Could not load the library");
      main.innerHTML = "";
      main.appendChild(el("div", { class: "wrap" }, [
        el("h1", { text: "Could not load the library" }),
        el("p", { class: "muted", text: String(e.message) })
      ]));
    });
  }

  window.addEventListener("hashchange", route);

  /* Cloudflare's beacon, with spa mode on, records pushState and popstate.
     This reader moves by setting the hash, which is neither, so a session
     spent reading never reached the analytics. A popstate fired from here
     is what the beacon already listens for. A real Back is a popstate that
     arrives before the hashchange, and that one is not sent twice. */
  (function trackHash() {
    var viaPop = false;
    window.addEventListener("popstate", function () { viaPop = true; });
    window.addEventListener("hashchange", function () {
      if (viaPop) { viaPop = false; return; }
      window.dispatchEvent(new PopStateEvent("popstate"));
      viaPop = false;
    });
  })();

  document.addEventListener("keydown", function (e) {
    if (e.target.matches("input, textarea, select")) return;
    if (e.key === "/") { e.preventDefault(); location.hash = "#/search"; return; }
    if (e.key === "l" || e.key === "L") {
      var listen = document.querySelector("[data-listen]");
      if (listen) { e.preventDefault(); listen.click(); }
      return;
    }
    var pager = document.querySelectorAll(".pager a");
    if (e.key === "ArrowLeft" && pager.length) {
      var prev = Array.prototype.find.call(pager, function (a) { return a.textContent.indexOf("←") === 0; });
      if (prev) location.hash = prev.getAttribute("href");
    }
    if (e.key === "ArrowRight" && pager.length) {
      var next = Array.prototype.find.call(pager, function (a) { return a.textContent.indexOf("→") !== -1; });
      if (next) location.hash = next.getAttribute("href");
    }
  });

  refreshResume();
  /* IndexedDB is read after the first paint. If it held something
     localStorage did not -- a diary written while the quota was full, or a
     list localStorage lost -- the pages that show it are drawn again. */
  store.ready(function () {
    if (!idb.changed) return;
    refreshResume();
    var a = document.activeElement;
    if (a && /^(input|textarea|select)$/i.test(a.tagName) && a.value) return;
    if (/^#\/(saved|diary)\b/.test(location.hash)) route();
  });
  if (store.get("account", null)) withAccount(function () {});
  initLexicon();
  initLookupKeys();
  initIntro();
  initTour();
  initInstall();
  route();
})();
