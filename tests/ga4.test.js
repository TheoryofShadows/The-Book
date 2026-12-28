'use strict';
/* Google Analytics loads only on the live site, and funnel actions reach it.
   Everything runs in a fake page: no request leaves this process. */
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { webcrypto } = require('crypto');
const root = path.resolve(__dirname, '..');
const read = f => fs.readFileSync(path.join(root, 'docs', 'assets', f), 'utf8');

function storage() {
  const m = new Map();
  return { getItem: k => m.has(k) ? m.get(k) : null, setItem: (k, v) => m.set(k, String(v)) };
}

function page(href, opts = {}) {
  const location = new URL(href);
  const listeners = {}, scripts = [], beacons = [], timers = [];
  const elements = {};
  for (const id of ['guide-status', 'guide-download', 'payment-status', 'guide-title', 'guide-thanks']) {
    elements[id] = { textContent: '', hidden: true };
  }
  const document = {
    currentScript: opts.gaOnly ? { getAttribute: n => n === 'data-ga-only' ? '1' : null } : null,
    referrer: opts.referrer || '',
    title: 'Download your map guide',
    addEventListener(type, fn) { (listeners[type] ||= []).push(fn); },
    createElement() {
      const attrs = {};
      return { setAttribute(n, v) { attrs[n] = v; }, getAttribute(n) { return n in attrs ? attrs[n] : null; } };
    },
    querySelector(sel) { return opts.noTrack ? null : {}; },
    getElementById(id) { return elements[id] || null; }
  };
  document.head = { appendChild(s) { scripts.push(s); } };
  const window = {
    location, crypto: webcrypto,
    localStorage: opts.localStorage || storage(),
    sessionStorage: opts.sessionStorage || storage()
  };
  const ctx = {
    window, document, location, URL, URLSearchParams, TextEncoder, Uint8Array,
    navigator: opts.noBeacon ? {} : { sendBeacon(url, body) { beacons.push(JSON.parse(body)); } },
    setTimeout(fn, ms) { timers.push(fn); return timers.length; },
    clearTimeout() {},
    fetch: async () => ({ json: async () => opts.response || {} })
  };
  vm.createContext(ctx);
  const run = f => vm.runInContext(read(f), ctx, { filename: f });
  run('analytics.js');
  run('track.js');
  return {
    window, ctx, scripts, beacons, timers, run,
    events(name) {
      return (window.dataLayer || []).map(x => Array.from(x))
        .filter(x => x[0] === 'event' && (!name || x[1] === name))
        .map(x => ({ name: x[1], params: JSON.parse(JSON.stringify(x[2] || {})) }));
    },
    fire(type, target) { for (const fn of listeners[type] || []) fn({ target }); }
  };
}

function el(tag, attrs) {
  const e = {
    getAttribute: n => n in attrs ? attrs[n] : null,
    closest(sel) {
      return sel.split(',').some(part => {
        part = part.trim();
        if (part === 'a[href]') return tag === 'a' && 'href' in attrs;
        if (part === 'a[data-track]') return tag === 'a' && 'data-track' in attrs;
        if (part === 'button[data-track]') return tag === 'button' && 'data-track' in attrs;
        return false;
      }) ? e : null;
    },
    querySelector() { return e.button || null; }
  };
  return e;
}

function same(a, b) { assert.strictEqual(JSON.stringify(a), JSON.stringify(b)); }
const settle = async () => { for (let i = 0; i < 5; i++) await new Promise(r => setTimeout(r, 10)); };

(async () => {
  for (const href of ['http://127.0.0.1:8000/guide/', 'http://localhost:8000/guide/',
                      'https://the-book.pages.dev/guide/', 'https://preview.the-book.pages.dev/guide/',
                      'file:///tmp/docs/guide/index.html', 'https://thebookandme.com.example.org/guide/',
                      'https://www.thebookandme.com/guide/']) {
    const p = page(href);
    assert.strictEqual(p.scripts.length, 0, href);
    assert.strictEqual(p.window.gtag, undefined, href);
    assert.strictEqual(p.window.dataLayer, undefined, href);
    // Even if another script defines gtag, the tracker stays silent off the live host.
    const calls = [];
    p.window.gtag = (...args) => calls.push(args);
    p.run('track.js');
    p.fire('submit', el('form', { action: '/guide/go/map' }));
    p.fire('click', el('a', { href: '/support/go/coffee/' }));
    assert.strictEqual(calls.length, 0, href);
  }

  const live = page('https://thebookandme.com/guide/');
  assert(live.scripts.some(s => s.src === 'https://www.googletagmanager.com/gtag/js?id=G-931RPLYML2'));
  assert.strictEqual(live.events('guide_view').length, 1);
  assert.strictEqual(page('https://thebookandme.com/guide/download/').events('guide_view').length, 0);

  const button = el('button', { 'data-track': 'buy_click', 'data-src': 'guide-page-enoch' });
  const form = el('form', { action: '/guide/go/enoch' });
  form.button = button;
  live.fire('click', button);
  live.fire('submit', form);
  live.fire('click', el('a', { href: '/guide/go/map?ref=test' }));
  same(live.events('checkout_start').map(e => e.params.guide), ['enoch', 'map']);
  same(JSON.parse(JSON.stringify(live.beacons)), [{ e: 'buy_click', s: 'guide-page-enoch' }]);

  const support = page('https://thebookandme.com/support/', { noBeacon: true });
  support.fire('click', el('a', { href: 'go/coffee/', 'data-track': 'checkout_click', 'data-src': 'coffee' }));
  support.fire('click', el('a', { href: '/support/' }));
  support.fire('click', el('a', { href: '/support/thanks/' }));
  support.fire('click', el('a', { href: 'https://example.org/support/' }));
  support.fire('click', el('a', { href: '/guide/' }));
  same(support.events('support_click').map(e => e.params.support_option), ['coffee', 'support_page']);

  const home = page('https://thebookandme.com/', { noTrack: true, gaOnly: true });
  const loaded = home.scripts.filter(s => s.src === '/assets/track.js');
  assert.strictEqual(loaded.length, 1);
  assert.strictEqual(loaded[0].getAttribute('data-ga-only'), '1');
  home.fire('click', el('a', { href: '/support/go/coffee/', 'data-track': 'checkout_click', 'data-src': 'footer-coffee' }));
  assert.strictEqual(home.events('support_click').length, 1);
  assert.strictEqual(home.beacons.length, 0);

  const blocked = page('https://thebookandme.com/support/');
  blocked.window.gtag = () => { throw new Error('blocked'); };
  assert.doesNotThrow(() => blocked.fire('click', el('a', { href: 'go/coffee/' })));

  const analytics = { amount_cents: 300, currency: 'usd', created_at: Date.now(), choice: 'guide-enoch' };
  const id = 'cs_live_example';
  const local = storage();
  const guideUrl = 'https://thebookandme.com/guide/download/?session_id=' + id;

  const unpaid = page(guideUrl, { response: { paid: false } });
  unpaid.run('guide-download.js');
  await settle();
  assert.strictEqual(unpaid.events('purchase').length, 0);

  const paid = page(guideUrl, { localStorage: local, response: { paid: true, product: 'enoch', analytics } });
  paid.run('guide-download.js');
  await settle();
  const purchases = paid.events('purchase');
  assert.strictEqual(purchases.length, 1);
  assert.strictEqual(purchases[0].params.value, 3);
  assert.strictEqual(purchases[0].params.currency, 'USD');
  assert.strictEqual(purchases[0].params.items[0].item_id, 'guide-enoch');
  assert.match(purchases[0].params.transaction_id, /^[a-f0-9]{64}$/);
  assert(!JSON.stringify((paid.window.dataLayer || []).map(x => Array.from(x))).includes(id));

  const reload = page(guideUrl, { localStorage: local, response: { paid: true, product: 'enoch', analytics } });
  reload.run('guide-download.js');
  await settle();
  assert.strictEqual(reload.events('purchase').length, 0);

  for (const [sid, data] of [
    ['cs_test_example', analytics],
    ['cs_live_old', { ...analytics, created_at: Date.now() - 49 * 3600 * 1000 }]
  ]) {
    const p = page('https://thebookandme.com/guide/download/?session_id=' + sid,
                   { response: { paid: true, product: 'map', analytics: data } });
    p.run('guide-download.js');
    await settle();
    assert.strictEqual(p.events('purchase').length, 0);
  }

  const thanks = page('https://thebookandme.com/support/thanks/?session_id=cs_live_support',
    { response: { verified: true, analytics: { amount_cents: 500, currency: 'usd', created_at: Date.now(), choice: 'once-5' } } });
  thanks.run('support-thanks.js');
  await settle();
  assert.strictEqual(thanks.events('purchase').length, 1);
  assert.strictEqual(thanks.events('purchase')[0].params.value, 5);

  const next = page('https://thebookandme.com/contents/', { referrer: guideUrl });
  const cfg = Array.from(next.window.dataLayer).map(x => Array.from(x)).find(x => x[0] === 'config');
  assert.strictEqual(cfg[2].page_referrer, 'https://thebookandme.com/guide/download/');

  // The reader's search runs inside app.js; execute just the reporting block.
  const app = read('app.js');
  const start = app.indexOf('    var gaSearchTimer;');
  const end = app.indexOf('      /* Remembered here rather than in the input handler', start);
  assert(start >= 0 && end > start);
  const sp = page('https://thebookandme.com/');
  const pending = [];
  sp.ctx.setTimeout = fn => { pending.push(fn); return pending.length; };
  sp.ctx.clearTimeout = n => { if (n) pending[n - 1] = null; };
  vm.runInContext('var runId = 0;\n' + app.slice(start, end) + '\n}\nthis.search = run;', sp.ctx);
  sp.ctx.search('Eno');
  sp.ctx.search('Enoch');
  pending.splice(0).forEach(fn => fn && fn());
  sp.ctx.search('reader@example.com');
  pending.splice(0).forEach(fn => fn && fn());
  same(sp.events('site_search').map(e => e.params.search_term), ['Enoch']);

  console.log('GA4 checks passed');
})().catch(e => { console.error(e); process.exit(1); });
