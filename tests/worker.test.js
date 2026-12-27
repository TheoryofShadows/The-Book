'use strict';

/* The account API, with no browser.
 *
 *   node tests/worker.test.js
 *
 * Runs the real worker/worker.js handler against an in-memory store, and again
 * against the D1 store on SQLite (node:sqlite, Node 22.13+) when that is
 * available -- it is skipped, and says so, on older Node. Nothing here touches
 * the network or Cloudflare.
 */

const path = require('path');
const { pathToFileURL } = require('url');

let passed = 0; const failed = [];
function check(name, ok, detail) {
  if (ok) passed++; else failed.push(name + (detail ? ' -- ' + detail : ''));
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${name}${!ok && detail ? '  (' + detail + ')' : ''}`);
}

/* A D1 look-alike on node:sqlite: prepare().bind().run/first/all and batch(). */
function d1Shim(DatabaseSync, sql) {
  const db = new DatabaseSync(':memory:');
  db.exec(sql);
  const wrap = (text) => {
    // Prepared when first run, as D1 does: a batch may create a table that a
    // later statement in the same batch writes to.
    let prepared = null;
    const stmt = new Proxy({}, { get: (_, k) => { prepared = prepared || db.prepare(text); return prepared[k].bind(prepared); } });
    let args = [];
    const o = {
      bind: (...a) => { args = a; return o; },
      run: async () => { const info = stmt.run(...args); return { success: true, meta: { changes: Number(info.changes) } }; },
      first: async () => { const r = stmt.get(...args); return r === undefined ? null : { ...r }; },
      all: async () => ({ results: stmt.all(...args).map(r => ({ ...r })) }),
      _exec: () => stmt.run(...args)
    };
    return o;
  };
  return {
    prepare: wrap,
    batch: async (list) => { for (const s of list) s._exec(); return []; }
  };
}

async function suite(label, W, makeStore) {
  console.log('\n' + label);
  const ORIGIN = 'https://thebookandme.test';
  let clock = 1_800_000_000_000;
  const sent = [];
  const env = {
    SITE_ORIGIN: ORIGIN,
    EMAIL: { send: async (m) => { sent.push(m); } },
    MAIL_FROM: 'The Book and Me <login@thebookandme.com>'
  };
  const store = makeStore();
  const handler = W.createHandler({ store: () => store, now: () => clock });

  let ipCounter = 0;
  async function call(method, p, { body, cookie, origin = ORIGIN, type = 'application/json', ip, e = env } = {}) {
    const headers = {};
    if (origin !== null && method === 'POST') headers.origin = origin;
    if (type && body !== undefined) headers['content-type'] = type;
    if (cookie) headers.cookie = cookie;
    headers['cf-connecting-ip'] = ip || ('203.0.113.' + (++ipCounter % 250));
    const res = await handler(new Request(ORIGIN + p, {
      method, headers, body: body === undefined ? undefined : (typeof body === 'string' ? body : JSON.stringify(body))
    }), e);
    let json = null;
    const text = await res.text();
    try { json = JSON.parse(text); } catch (err) { /* export is JSON too */ }
    return { status: res.status, json, headers: res.headers, text };
  }
  const cookieOf = (r) => (r.headers.get('set-cookie') || '').split(';')[0];
  async function signIn(email, e) {
    sent.length = 0;
    const r = await call('POST', '/api/auth/request', { body: { email }, e: e || env });
    if (r.status !== 200) throw new Error('request failed ' + r.status + ' ' + r.text);
    const token = /#\/account\/verify\/([\w-]+)/.exec(sent[0].text)[1];
    const v = await call('POST', '/api/auth/verify', { body: { token } });
    return { cookie: cookieOf(v), token, verify: v };
  }

  // ---- sign-in
  check('health says accounts are on and which mail path', (await call('GET', '/api/health')).json.mail === 'cloudflare-email');
  check('health with no mail binding says null, not a guess',
        (await call('GET', '/api/health', { e: { SITE_ORIGIN: ORIGIN } })).json.mail === null);
  {
    const r = await call('POST', '/api/auth/request', { body: { email: 'a@b.co' }, e: { SITE_ORIGIN: ORIGIN } });
    check('no mailer configured -> 503 email_not_configured (nothing pretends to be sent)',
          r.status === 503 && r.json.error === 'email_not_configured');
  }
  check('a malformed address is refused',
        (await call('POST', '/api/auth/request', { body: { email: 'nope' } })).status === 400);
  check('an address with header-injection characters is refused',
        (await call('POST', '/api/auth/request', { body: { email: 'a@b.co\r\nBcc: x@y.z' } })).status === 400);
  check('a cross-origin POST is refused',
        (await call('POST', '/api/auth/request', { body: { email: 'a@b.co' }, origin: 'https://evil.test' })).status === 403);
  check('a POST with no Origin is refused',
        (await call('POST', '/api/auth/request', { body: { email: 'a@b.co' }, origin: null })).status === 403);
  check('a form-encoded POST is refused',
        (await call('POST', '/api/auth/request', { body: 'email=a@b.co', type: 'application/x-www-form-urlencoded' })).status === 400);
  check('the hidden field makes a silent no-op, with no email sent', await (async () => {
    sent.length = 0;
    const r = await call('POST', '/api/auth/request', { body: { email: 'bot@b.co', website: 'x' } });
    return r.status === 200 && sent.length === 0;
  })());

  const a = await signIn('Reader.One@Example.com');
  check('the sign-in email carries a link on the site origin, token in the fragment',
        /^https:\/\/thebookandme\.test\/#\/account\/verify\/[\w-]{40,}$/m.test(sent[0].text) && sent[0].to === 'reader.one@example.com');
  check('the sign-in email is plain-explanatory and has no tracking pixel', !/<img/i.test(sent[0].html));
  const setCookie = a.verify.headers.get('set-cookie') || '';
  check('the session cookie is HttpOnly, Secure, SameSite=Lax and scoped to /api',
        /HttpOnly/.test(setCookie) && /Secure/.test(setCookie) && /SameSite=Lax/.test(setCookie) && /Path=\/api/.test(setCookie), setCookie);
  check('a link is single-use', (await call('POST', '/api/auth/verify', { body: { token: a.token } })).json.error === 'expired_or_used');
  {
    sent.length = 0;
    await call('POST', '/api/auth/request', { body: { email: 'late@example.com' } });
    const token = /verify\/([\w-]+)/.exec(sent[0].text)[1];
    clock += 16 * 60 * 1000;
    const r = await call('POST', '/api/auth/verify', { body: { token } });
    check('a link expires after 15 minutes', r.status === 400 && r.json.error === 'expired_or_used');
  }
  check('a made-up token is refused', (await call('POST', '/api/auth/verify', { body: { token: 'x'.repeat(43) } })).status === 400);
  check('the same address gets the same account', (await signIn('reader.one@example.com')).verify.json.email === 'reader.one@example.com');

  // ---- sessions
  check('me with no cookie says signed out', (await call('GET', '/api/me')).json.signedIn === false);
  check('me with the cookie says who', (await call('GET', '/api/me', { cookie: a.cookie })).json.email === 'reader.one@example.com');
  check('sync without a session is 401', (await call('POST', '/api/sync', { body: { changes: [] } })).status === 401);
  check('a forged cookie is 401', (await call('POST', '/api/sync', { body: { changes: [] }, cookie: 'tbm_session=' + 'a'.repeat(43) })).status === 401);

  // ---- sync: last write wins per item
  const b = await signIn('reader.one@example.com'); // second device, same user
  const T = clock;
  let r = await call('POST', '/api/sync', { cookie: a.cookie, body: { since: 0, changes: [
    { k: 'saved:amos/2/v1', v: JSON.stringify({ id: 'amos/2/v1', note: 'first' }), t: T - 1000 },
    { k: 'last', v: JSON.stringify({ work: 'amos', chapter: 1 }), t: T - 500 },
    { k: 'set:theme', v: '"dark"', t: T - 500 }
  ] } });
  check('device A pushes three items', r.status === 200 && Array.isArray(r.json.items));
  r = await call('POST', '/api/sync', { cookie: b.cookie, body: { since: 0, changes: [] } });
  check('device B pulls all three', r.json.items.length === 3);
  const cursor = r.json.now;
  await call('POST', '/api/sync', { cookie: b.cookie, body: { since: cursor, changes: [
    { k: 'saved:amos/2/v1', v: JSON.stringify({ id: 'amos/2/v1', note: 'newer from B' }), t: T + 10 }] } });
  await call('POST', '/api/sync', { cookie: a.cookie, body: { since: cursor, changes: [
    { k: 'saved:amos/2/v1', v: JSON.stringify({ id: 'amos/2/v1', note: 'older from A' }), t: T + 5 }] } });
  clock += 5000;
  r = await call('POST', '/api/sync', { cookie: a.cookie, body: { since: 0, changes: [] } });
  const note = JSON.parse(r.json.items.find(i => i.k === 'saved:amos/2/v1').v).note;
  check('the newer edit wins, not the later arrival', note === 'newer from B', note);
  clock += 5000;
  await call('POST', '/api/sync', { cookie: b.cookie, body: { since: 0, changes: [{ k: 'saved:amos/2/v1', d: 1, t: T + 50 }] } });
  r = await call('POST', '/api/sync', { cookie: a.cookie, body: { since: 0, changes: [] } });
  const dead = r.json.items.find(i => i.k === 'saved:amos/2/v1');
  check('a deletion reaches the other device as a tombstone with no content', dead && dead.d === 1 && dead.v === null);
  check('an older edit cannot resurrect a deleted item', await (async () => {
    await call('POST', '/api/sync', { cookie: a.cookie, body: { changes: [{ k: 'saved:amos/2/v1', v: '{"id":"amos/2/v1"}', t: T + 20 }] } });
    const x = await call('POST', '/api/sync', { cookie: b.cookie, body: { since: 0, changes: [] } });
    return x.json.items.find(i => i.k === 'saved:amos/2/v1').d === 1;
  })());
  check('since returns only what changed after it', await (async () => {
    const x = await call('POST', '/api/sync', { cookie: a.cookie, body: { since: clock + 100000, changes: [] } });
    return x.json.items.length === 0;
  })());
  check('a time far in the future is clamped, so a bad clock cannot pin an item forever', await (async () => {
    await call('POST', '/api/sync', { cookie: a.cookie, body: { changes: [{ k: 'set:reader-size', v: '1.2', t: clock + 10 * 365 * 86400000 }] } });
    await call('POST', '/api/sync', { cookie: b.cookie, body: { changes: [{ k: 'set:reader-size', v: '1.3', t: clock + 3 * 60 * 1000 }] } });
    const x = await call('POST', '/api/sync', { cookie: a.cookie, body: { since: 0, changes: [] } });
    return JSON.parse(x.json.items.find(i => i.k === 'set:reader-size').t) <= clock + 60 * 1000;
  })());

  // ---- validation and limits
  const bad = async (change) => (await call('POST', '/api/sync', { cookie: a.cookie, body: { changes: [change] } })).status;
  check('a key outside the allowed shapes is refused', await bad({ k: 'admin:x', v: '1', t: 1 }) === 400);
  check('a key with whitespace is refused', await bad({ k: 'saved:a b', v: '1', t: 1 }) === 400);
  check('a value that is not JSON text is refused', await bad({ k: 'set:theme', v: 'not json{', t: 1 }) === 400);
  check('a value over 32 KB is refused', await bad({ k: 'diary:x', v: JSON.stringify('x'.repeat(40000)), t: 1 }) === 400);
  check('more than 500 changes in one request is refused',
        (await call('POST', '/api/sync', { cookie: a.cookie, body: { changes: Array.from({ length: 501 }, (_, i) => ({ k: 'set:a' + i, v: '1', t: 1 })) } })).status === 413);

  // ---- isolation
  const other = await signIn('someone.else@example.com');
  r = await call('POST', '/api/sync', { cookie: other.cookie, body: { since: 0, changes: [] } });
  check("another reader never sees this reader's items", r.status === 200 && r.json.items.length === 0);

  // ---- export, signout, delete
  r = await call('GET', '/api/export', { cookie: a.cookie });
  const exp = JSON.parse(r.text);
  check('export is an attachment with the reader\'s own live items and email',
        /attachment/.test(r.headers.get('content-disposition')) && exp.email === 'reader.one@example.com' &&
        exp.items.some(i => i.key === 'last') && !exp.items.some(i => i.key === 'saved:amos/2/v1'));
  check('export of another reader does not contain it', JSON.parse((await call('GET', '/api/export', { cookie: other.cookie })).text).items.length === 0);

  r = await call('POST', '/api/signout', { cookie: b.cookie, body: {} });
  check('sign-out clears the cookie', /Max-Age=0/.test(r.headers.get('set-cookie')));
  check('and that session is dead, while the other device still works',
        (await call('GET', '/api/me', { cookie: b.cookie })).json.signedIn === false &&
        (await call('GET', '/api/me', { cookie: a.cookie })).json.signedIn === true);

  check('delete needs the explicit confirmation', (await call('POST', '/api/delete', { cookie: a.cookie, body: {} })).status === 400);
  r = await call('POST', '/api/delete', { cookie: a.cookie, body: { confirm: 'delete' } });
  check('delete succeeds and clears the cookie', r.status === 200 && /Max-Age=0/.test(r.headers.get('set-cookie')));
  check('every session of a deleted account is dead', (await call('GET', '/api/me', { cookie: a.cookie })).json.signedIn === false);
  const again = await signIn('reader.one@example.com');
  check('signing in again makes a new, empty account',
        again.verify.json.items === 0 &&
        (await call('POST', '/api/sync', { cookie: again.cookie, body: { since: 0, changes: [] } })).json.items.length === 0);
  check('the other reader is untouched by it',
        (await call('GET', '/api/me', { cookie: other.cookie })).json.signedIn === true);

  // ---- abuse limits
  {
    const e2 = { SITE_ORIGIN: ORIGIN, EMAIL: { send: async () => {} } };
    let codes = [];
    for (let i = 0; i < 7; i++) codes.push((await call('POST', '/api/auth/request', { body: { email: 'flood@example.com' }, e: e2 })).status);
    check('the sixth sign-in link for one address in an hour is refused', codes.slice(0, 5).every(c => c === 200) && codes[5] === 429, codes.join());
    codes = [];
    for (let i = 0; i < 17; i++) codes.push((await call('POST', '/api/auth/request', { body: { email: 'user' + i + '@example.com' }, ip: '198.51.100.7', e: e2 })).status);
    check('one connection is limited too', codes.includes(429) && codes[0] === 200, codes.join());
    const e3 = { SITE_ORIGIN: ORIGIN, MAIL_DAILY_CAP: '3', EMAIL: { send: async () => {} } };
    clock += 3 * 86400000;
    codes = [];
    for (let i = 0; i < 5; i++) codes.push((await call('POST', '/api/auth/request', { body: { email: 'cap' + i + '@example.com' }, e: e3 })).status);
    check('the site-wide daily cap protects the mail quota', codes.filter(c => c === 200).length === 3 && codes[4] === 429, codes.join());
  }

  // ---- mail providers and dev mode
  {
    const calls = [];
    const realFetch = global.fetch;
    global.fetch = async (u, init) => { calls.push({ u: String(u), init }); return new Response('{}', { status: 200 }); };
    clock += 3 * 86400000;
    const r1 = await call('POST', '/api/auth/request', { body: { email: 'viaresend@example.com' }, e: { SITE_ORIGIN: ORIGIN, RESEND_API_KEY: 'test-key', MAIL_FROM: 'X <x@y.z>' } });
    global.fetch = realFetch;
    const payload = calls[0] && JSON.parse(calls[0].init.body);
    check('Resend path posts to the Resend API with the key and recipient',
          r1.status === 200 && calls[0].u === 'https://api.resend.com/emails' &&
          calls[0].init.headers.Authorization === 'Bearer test-key' && payload.to[0] === 'viaresend@example.com' && payload.from === 'X <x@y.z>');
    check('the API key never appears in a response', !JSON.stringify(r1.json).includes('test-key'));
    global.fetch = async () => new Response('no', { status: 500 });
    const r2 = await call('POST', '/api/auth/request', { body: { email: 'fails@example.com' }, e: { SITE_ORIGIN: ORIGIN, RESEND_API_KEY: 'k' } });
    global.fetch = realFetch;
    check('a provider failure is reported as mail_failed, not as success', r2.status === 502 && r2.json.error === 'mail_failed');
    const remote = await call('POST', '/api/auth/request', { body: { email: 'dev@example.com' }, e: { AUTH_DEV_MODE: '1', SITE_ORIGIN: ORIGIN } });
    check('dev mode is ignored on a real host (a link would be an account takeover)', remote.status === 503 && !remote.json.devLink);
  }

  // ---- the weekly chapter email
  {
    const order = { chapters: [
      { title: '1 Enoch 1', part: 'The Book of the Watchers', url: '/read/1-enoch/1/', excerpt: 'The words of the blessing of Enoch.' },
      { title: '1 Enoch 2', part: 'The Book of the Watchers', url: '/read/1-enoch/2/', excerpt: 'Observe ye everything.' }
    ] };
    const wenv = { SITE_ORIGIN: ORIGIN, RESEND_API_KEY: 'rk', MAIL_FROM: 'X <x@y.z>', WEEKLY_SECRET: 'sekrit',
                   ASSETS: { fetch: async () => new Response(JSON.stringify(order)) } };
    const calls = [];
    const realFetch = global.fetch;
    global.fetch = async (u, init) => { calls.push({ u: String(u), body: JSON.parse(init.body) }); return new Response('{"data":[]}', { status: 200 }); };
    const run = (body, auth = 'Bearer sekrit') => handler(new Request(ORIGIN + '/api/weekly/run', {
      method: 'POST', headers: { 'content-type': 'application/json', authorization: auth }, body: JSON.stringify(body) }), wenv)
      .then(async r => ({ status: r.status, json: await r.json() }));
    clock += 30 * 86400000;
    check('the weekly run refuses a wrong secret', (await run({ mode: 'send' }, 'Bearer nope')).status === 401);
    check('the weekly run refuses with no secret configured',
          (await handler(new Request(ORIGIN + '/api/weekly/run', { method: 'POST', headers: { 'content-type': 'application/json', authorization: 'Bearer ' } , body: '{"mode":"dry"}' }), { ...wenv, WEEKLY_SECRET: '' })).status === 401);
    await call('POST', '/api/subscribe', { body: { email: 'weekly.one@example.com' } });
    await call('POST', '/api/subscribe', { body: { email: 'weekly.two@example.com' } });
    let d = await run({ mode: 'dry' });
    check('a dry run sends nothing and says nobody is due before the week begins',
          d.status === 200 && calls.length === 0 && d.json.due === 0, JSON.stringify(d.json));
    clock = W.weekStart(clock) + W.WEEKLY.weekMs + 3600000; // the next Sunday, 13:00 UTC
    d = await run({ mode: 'dry' });
    check('a dry run counts who would get which chapter, names nobody, and sends nothing',
          d.json.due === 2 && d.json.preview['1 Enoch 1'] === 2 && !JSON.stringify(d.json).includes('weekly.one') && calls.length === 0, JSON.stringify(d.json));
    const t1 = await run({ mode: 'test', to: 'owner@example.com' });
    const m = calls[0] && calls[0].body[0];
    check('a test send is one email, marked [Test], through the Resend batch API',
          t1.status === 200 && calls.length === 1 && calls[0].u === 'https://api.resend.com/emails/batch' &&
          m.to[0] === 'owner@example.com' && /^\[Test\] This week's chapter: 1 Enoch 1/.test(m.subject), JSON.stringify(t1.json));
    check('the email has the chapter link, the excerpt, a plain footer and one-click unsubscribe headers',
          m.text.includes(ORIGIN + '/read/1-enoch/1/') && m.text.includes('The words of the blessing of Enoch.') &&
          /Unsubscribe \(one click\): https:\/\/thebookandme\.test\/api\/unsubscribe\?e=owner%40example\.com&t=[\w-]{32}/.test(m.text) &&
          m.headers['List-Unsubscribe-Post'] === 'List-Unsubscribe=One-Click' && !/<img/i.test(m.html));
    check('a test send moves nobody along', (await run({ mode: 'dry' })).json.due === 2);
    calls.length = 0;
    let s1 = await run({ mode: 'send' });
    check('the send goes to every due subscriber, each their next chapter',
          s1.json.sent === 2 && calls.length === 1 && calls[0].body.length === 2 &&
          calls[0].body.every(x => /1 Enoch 1/.test(x.subject)), JSON.stringify(s1.json));
    calls.length = 0;
    s1 = await run({ mode: 'send' });
    check('a second run the same week sends nothing', s1.json.sent === 0 && calls.length === 0);
    clock += W.WEEKLY.weekMs;
    s1 = await run({ mode: 'send' });
    check('the next week brings the next chapter', s1.json.sent === 2 && calls[0].body.every(x => /1 Enoch 2/.test(x.subject)));
    const link = /Unsubscribe \(one click\): (\S+)/.exec(calls[0].body[0].text)[1].replace(ORIGIN, '');
    const who = decodeURIComponent(/e=([^&]+)/.exec(link)[1]);
    let u = await handler(new Request(ORIGIN + link.replace(/t=[\w-]+/, 't=' + 'x'.repeat(32))), wenv);
    check('a forged unsubscribe token is refused', u.status === 400);
    u = await handler(new Request(ORIGIN + link), wenv);
    check('the unsubscribe link works in one click (GET) and says so', u.status === 200 && /Unsubscribed/.test(await u.text()));
    calls.length = 0;
    clock += W.WEEKLY.weekMs;
    s1 = await run({ mode: 'send' });
    check('an unsubscribed address gets nothing more', s1.json.sent === 1 && calls[0].body[0].to[0] !== who);
    const other = calls[0].body[0].to[0];
    const link2 = /Unsubscribe \(one click\): (\S+)/.exec(calls[0].body[0].text)[1];
    const p = await handler(new Request(link2, { method: 'POST', headers: { 'content-type': 'application/x-www-form-urlencoded' }, body: 'List-Unsubscribe=One-Click' }), wenv);
    check('the RFC 8058 one-click POST from a mail program works without an Origin', p.status === 200);
    calls.length = 0;
    clock += W.WEEKLY.weekMs;
    s1 = await run({ mode: 'send' });
    check('and that address is off the list too', s1.json.sent === 0 && s1.json.subscribers === 0, other);
    // the cap: fill the day, and the send waits rather than going over
    await call('POST', '/api/subscribe', { body: { email: 'weekly.three@example.com' } });
    clock += W.WEEKLY.weekMs;
    const day = Math.floor(clock / 86400000) * 24;
    await store.add('global', day, 75);
    calls.length = 0;
    s1 = await run({ mode: 'send' });
    check('the weekly send keeps sign-in room under the daily cap and waits for another day',
          s1.json.sent === 0 && s1.json.room === 0 && calls.length === 0, JSON.stringify(s1.json));
    clock += 86400000;
    s1 = await run({ mode: 'send' });
    check('the next day picks up who the cap left over', s1.json.sent === 1);
    global.fetch = realFetch;
  }

  // ---- Stripe reader-support webhook (signature required; no Origin)
  {
    const crypto = require('crypto');
    const secret = 'whsec_test_not_real';
    const stamp = Math.floor(clock / 1000);
    const sign = (body, t) => {
      const v1 = crypto.createHmac('sha256', secret).update(t + '.' + body).digest('hex');
      return 't=' + t + ',v1=' + v1;
    };
    const ev = (id, type, obj, livemode) => JSON.stringify({
      id, type, livemode: !!livemode,
      data: { object: obj }
    });
    const post = async (body, header, e) => {
      const headers = { 'content-type': 'application/json' };
      if (header) headers['stripe-signature'] = header;
      const res = await handler(new Request(ORIGIN + '/api/stripe/webhook', {
        method: 'POST', headers, body
      }), e);
      let j = null;
      const text = await res.text();
      try { j = JSON.parse(text); } catch (err) { /* ignore */ }
      return { status: res.status, json: j, text };
    };
    const senv = { ...env, STRIPE_WEBHOOK_SECRET: secret };

    const friend = ev('evt_1', 'checkout.session.completed', {
      id: 'cs_test_abc', amount_total: 300, currency: 'usd', mode: 'subscription',
      metadata: { project: 'thebookandme-support', choice: 'friend' }
    });
    let r = await post(friend, sign(friend, stamp), senv);
    check('a signed support checkout is stored', r.status === 200 && r.json && r.json.ok === true && !r.json.ignored);
    r = await call('GET', '/api/stripe/thanks?session_id=cs_test_abc');
    check('thanks confirms a verified session', r.status === 200 && r.json.verified === true);
    r = await post(friend, sign(friend, stamp), senv);
    check('a duplicate event is still 200 (idempotent)', r.status === 200);

    const other = ev('evt_2', 'checkout.session.completed', {
      id: 'cs_test_other', amount_total: 900, currency: 'usd', mode: 'subscription',
      metadata: { app: 'mcpx' }
    });
    r = await post(other, sign(other, stamp), senv);
    check('a signed event for another product is ignored', r.status === 200 && r.json && r.json.ignored === true);
    r = await call('GET', '/api/stripe/thanks?session_id=cs_test_other');
    check('thanks does not confirm an ignored session', r.json.verified === false);

    r = await post(friend, 't=' + stamp + ',v1=' + 'ab'.repeat(32), senv);
    check('a bad signature is refused', r.status === 400 && r.json.error === 'bad_signature');
    r = await post(friend, sign(friend, stamp), env);
    check('webhook without the secret says so', r.status === 503 && r.json.error === 'stripe_not_configured');
    r = await post(friend, sign(friend, stamp - 400), senv);
    check('a stale timestamp is refused', r.status === 400 && r.json.error === 'bad_signature');
    r = await call('GET', '/api/stripe/thanks?session_id=not-a-session');
    check('thanks rejects a malformed session id', r.json.verified === false);
    const inv = ev('evt_3', 'invoice.paid', {
      id: 'in_test_1', amount_paid: 300, currency: 'usd',
      metadata: { project: 'thebookandme-support', choice: 'friend' }
    });
    r = await post(inv, sign(inv, stamp), senv);
    check('a signed support invoice.paid is accepted', r.status === 200 && r.json && r.json.ok === true);
    // the map guide: a paid checkout is recorded, the buyer is emailed the link
    // once, and only a recorded session may download
    {
      const sent = [];
      const realFetch2 = global.fetch;
      global.fetch = async (u, init) => { sent.push({ u: String(u), body: JSON.parse(init.body) }); return new Response('{}', { status: 200 }); };
      const genv = { ...senv, RESEND_API_KEY: 're_test_not_real', MAIL_FROM: 'X <x@y.z>' };
      const guide = ev('evt_g1', 'checkout.session.completed', {
        id: 'cs_test_guide1', amount_total: 700, currency: 'usd', mode: 'payment', payment_status: 'paid',
        customer_details: { email: 'reader@example.com' },
        metadata: { project: 'thebookandme-guide', choice: 'guide' }
      });
      let g = await call('GET', '/api/guide/status?session_id=cs_test_guide1');
      check('guide status is unpaid before the webhook', g.status === 200 && g.json.paid === false);
      g = await post(guide, sign(guide, stamp), genv);
      check('a signed guide checkout is stored', g.status === 200 && g.json && g.json.ok === true && !g.json.ignored);
      check('the buyer is emailed the download link once', sent.length === 1 && sent[0].body.to[0] === 'reader@example.com' &&
            sent[0].body.text.includes('https://thebookandme.com/guide/download/?session_id=cs_test_guide1'), JSON.stringify(sent.map(x => x.body.to)));
      g = await post(guide, sign(guide, stamp), genv);
      check('a retried guide webhook sends no second email', g.status === 200 && sent.length === 1, String(sent.length));
      g = await call('GET', '/api/guide/status?session_id=cs_test_guide1');
      check('guide status is paid after the webhook', g.json.paid === true);
      g = await call('GET', '/api/guide/status?session_id=cs_test_abc');
      check('a support session is not a guide purchase', g.json.paid === false);
      const unpaid = ev('evt_g2', 'checkout.session.completed', {
        id: 'cs_test_guide2', amount_total: 700, currency: 'usd', mode: 'payment', payment_status: 'unpaid',
        customer_details: { email: 'later@example.com' },
        metadata: { project: 'thebookandme-guide', choice: 'guide' }
      });
      g = await post(unpaid, sign(unpaid, stamp), genv);
      check('an unpaid guide checkout is not recorded or emailed', g.json.ignored === true && sent.length === 1);
      g = await call('GET', '/api/guide/download?session_id=cs_test_guide2');
      check('download refuses a session that has not paid', g.status === 404);
      g = await call('GET', '/api/guide/download?session_id=nope');
      check('download refuses a malformed session id', g.status === 404);
      g = await call('GET', '/api/guide/download?session_id=cs_test_guide1');
      check('download without a staged PDF says it is not configured', g.status === 503 && g.json.error === 'guide_not_configured');
      check('the guide email names the guide', W.guideMessage('cs_x').subject === 'Your Bible Geography Map Guide');
      const enoch = ev('evt_e1', 'checkout.session.completed', {
        id: 'cs_test_enoch1', amount_total: 700, currency: 'usd', mode: 'payment', payment_status: 'paid',
        customer_details: { email: 'enoch@example.com' },
        metadata: { project: 'thebookandme-guide', choice: 'guide-enoch' }
      });
      g = await post(enoch, sign(enoch, stamp), genv);
      check('a paid Enoch companion checkout is stored and emailed', g.status === 200 && !g.json.ignored && sent.length === 2 &&
            sent[1].body.subject === 'Your The Book of Enoch Study & Timeline Companion', JSON.stringify(sent.map(x => x.body.subject)));
      g = await call('GET', '/api/guide/status?session_id=cs_test_enoch1');
      check('Enoch status is paid and names the product', g.json.paid === true && g.json.product === 'enoch', JSON.stringify(g.json));
      g = await call('GET', '/api/guide/status?session_id=cs_test_guide1');
      check('map guide status still names the map guide', g.json.paid === true && g.json.product === 'map', JSON.stringify(g.json));
      g = await call('GET', '/api/guide/download?session_id=cs_test_enoch1');
      check('Enoch download without a staged PDF says it is not configured', g.status === 503 && g.json.error === 'guide_not_configured');
      const dead = ev('evt_d1', 'checkout.session.completed', {
        id: 'cs_test_dead1', amount_total: 300, currency: 'usd', mode: 'payment', payment_status: 'paid',
        customer_details: { email: 'dead@example.com' },
        metadata: { project: 'thebookandme-guide', choice: 'guide-dead' }
      });
      g = await post(dead, sign(dead, stamp), genv);
      check('a paid Where Do the Dead Go? checkout is stored and emailed under its own name', g.status === 200 && !g.json.ignored && sent.length === 3 &&
            sent[2].body.subject === 'Your Where Do the Dead Go? Chronological Study Packet', JSON.stringify(sent.map(x => x.body.subject)));
      g = await call('GET', '/api/guide/status?session_id=cs_test_dead1');
      check('dead packet status is paid and names the product', g.json.paid === true && g.json.product === 'dead', JSON.stringify(g.json));
      g = await call('GET', '/api/guide/status?session_id=cs_test_guide1');
      check('map guide status is still the map guide after a dead packet sale', g.json.paid === true && g.json.product === 'map', JSON.stringify(g.json));
      g = await call('GET', '/api/guide/download?session_id=cs_test_dead1');
      check('dead packet download without a staged PDF says it is not configured', g.status === 503 && g.json.error === 'guide_not_configured');
      const worship = ev('evt_w1', 'checkout.session.completed', {
        id: 'cs_test_worship1', amount_total: 200, currency: 'usd', mode: 'payment', payment_status: 'paid',
        customer_details: { email: 'worship@example.com' },
        metadata: { project: 'thebookandme-guide', choice: 'guide-worship' }
      });
      g = await post(worship, sign(worship, stamp), genv);
      check('a paid They Hated the Worship checkout is stored and emailed under its own name', g.status === 200 && !g.json.ignored && sent.length === 4 &&
            sent[3].body.subject === 'Your They Hated the Worship — For Pastors Sermon Packet', JSON.stringify(sent.map(x => x.body.subject)));
      g = await call('GET', '/api/guide/status?session_id=cs_test_worship1');
      check('worship packet status is paid and names the product', g.json.paid === true && g.json.product === 'worship', JSON.stringify(g.json));
      g = await call('GET', '/api/guide/status?session_id=cs_test_dead1');
      check('dead packet status is still the dead packet after a worship sale', g.json.paid === true && g.json.product === 'dead', JSON.stringify(g.json));
      g = await call('GET', '/api/guide/download?session_id=cs_test_worship1');
      check('worship packet download without a staged PDF says it is not configured', g.status === 503 && g.json.error === 'guide_not_configured');
      global.fetch = realFetch2;
    }
    const h = await call('GET', '/api/health', { e: senv });
    check('health reports stripe when the secret is set', h.json.stripe === true);
    const h2 = await call('GET', '/api/health');
    check('health reports stripe off without the secret', h2.json.stripe === false);
  }

  // ---- /guide/go/<map|enoch>: Worker-made Checkout Sessions that cancel back to /guide/
  //      A plain GET never opens a session; only a same-site POST (a pressed buy button) does.
  {
    const env2 = { ASSETS: { fetch: async () => new Response('static') } };
    const UA = 'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131 Mobile Safari/537.36';
    const browser = { 'user-agent': UA };
    const site = { 'user-agent': UA, origin: 'https://thebookandme.com', 'content-type': 'application/x-www-form-urlencoded' };
    const go = (p, headers = browser, e = env2, method = 'GET', body) =>
      W.default.fetch(new Request('https://thebookandme.com' + p, { method, headers, body }), e);
    const post = (p, fields, headers = site, e) => go(p, headers, e || keyed, 'POST', new URLSearchParams(fields).toString());
    const realFetch = global.fetch;
    let calls = [];
    global.fetch = async (u, init) => {
      calls.push({ u: String(u), auth: init.headers.authorization, body: new URLSearchParams(init.body) });
      return new Response(JSON.stringify({ url: 'https://checkout.stripe.com/c/pay/cs_live_fake' }), { status: 200 });
    };
    const keyed = { ...env2, STRIPE_SECRET_KEY: 'sk_test_not_real' };

    // GET: browsers, spoofed browser User-Agents, crawlers, HEAD -- none opens a session.
    for (const ua of [UA, 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
      'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36',
      'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1']) {
      for (const p of ['/guide/go/map?ref=guide-page', '/guide/go/enoch?ref=guide-page-enoch', '/guide/go/enoch?ref=enoch-hub']) {
        const g = await go(p, { 'user-agent': ua }, keyed);
        const html = await g.text();
        check('GET ' + p + ' with a browser UA opens no session and shows the continue page',
          g.status === 200 && /text\/html/.test(g.headers.get('content-type') || '') && calls.length === 0 &&
          html.includes('<form method="post" action="/guide/go/' + (p.includes('/enoch') ? 'enoch' : 'map') + '">') &&
          !html.includes('checkout.stripe.com'), g.status + ' calls=' + calls.length);
      }
    }
    let g = await go('/guide/go/map?ref=place-mount-carmel', browser, keyed);
    check('the continue page keeps the ref in a hidden field', (await g.text()).includes('<input type="hidden" name="ref" value="place-mount-carmel">'));
    g = await go('/guide/go/map?ref=%3Cbad%3E', browser, keyed);
    check('a malformed ref is not echoed on the continue page', !(await g.text()).includes('name="ref"'));
    for (const ua of ['Googlebot/2.1 (+http://www.google.com/bot.html)', 'curl/8.5', 'python-requests/2.31', '']) {
      const b = await go('/guide/go/map', ua ? { 'user-agent': ua } : {}, keyed);
      check('a crawler GET (' + (ua || 'no UA') + ') is sent to /guide/ and opens no session',
        b.status === 303 && b.headers.get('location') === 'https://thebookandme.com/guide/' && calls.length === 0);
    }
    let r = await go('/guide/go/map', browser, keyed, 'HEAD');
    check('HEAD opens no session', r.status === 303 && calls.length === 0);
    r = await go('/guide/go/map', site, keyed, 'PUT');
    check('PUT is refused', r.status === 405 && calls.length === 0);
    r = await go('/guide/go/other', browser, keyed);
    check('an unknown guide goes to /guide/', r.status === 303 && r.headers.get('location') === 'https://thebookandme.com/guide/' && calls.length === 0);
    check('no GET opened a session', calls.length === 0, 'calls=' + calls.length);

    // POST from a pressed buy button on this site opens the session.
    calls = [];
    r = await post('/guide/go/map', { ref: 'place-mount-carmel' });
    let html = await r.text();
    let c = calls[0];
    check('a buy-button POST for the map opens a Checkout Session and carries the buyer on to it',
      r.status === 200 && calls.length === 1 && c.u === 'https://api.stripe.com/v1/checkout/sessions' &&
      html.includes('content="0;url=https://checkout.stripe.com/c/pay/cs_live_fake"') &&
      html.includes('href="https://checkout.stripe.com/c/pay/cs_live_fake"'), r.status + ' calls=' + calls.length);
    check('map session uses the existing $3 map price, cancels to /guide/, succeeds to the download page',
      c && c.body.get('line_items[0][price]') === 'price_1Ur7daCJ8WGcNSoKoHk9JDNc' && c.body.get('mode') === 'payment' &&
      c.body.get('cancel_url') === 'https://thebookandme.com/guide/' &&
      c.body.get('success_url') === 'https://thebookandme.com/guide/download/?session_id={CHECKOUT_SESSION_ID}', c && c.body.toString());
    check('map session carries the Payment Link metadata and the ref as client_reference_id',
      c && c.body.get('metadata[project]') === 'thebookandme-guide' && c.body.get('metadata[choice]') === 'guide' &&
      c.body.get('payment_intent_data[metadata][choice]') === 'guide' && c.body.get('client_reference_id') === 'place-mount-carmel');
    check('guide go responses are no-store and noindex', r.headers.get('cache-control') === 'no-store' && /noindex/.test(r.headers.get('x-robots-tag') || ''));
    calls = [];
    r = await post('/guide/go/enoch/', { ref: 'enoch-note' });
    c = calls[0];
    check('a buy-button POST for Enoch uses the existing $3 Enoch price and choice guide-enoch',
      r.status === 200 && c && c.body.get('line_items[0][price]') === 'price_1Ur7dgCJ8WGcNSoKBGyu9KCw' &&
      c.body.get('metadata[choice]') === 'guide-enoch' && c.body.get('client_reference_id') === 'enoch-note' &&
      c.body.get('cancel_url') === 'https://thebookandme.com/guide/', c && c.body.toString());
    calls = [];
    r = await post('/guide/go/enoch?src=enoch-hub', {});
    check('a ref in the query (?src=) is still forwarded on POST', calls[0] && calls[0].body.get('client_reference_id') === 'enoch-hub');
    calls = [];
    r = await post('/guide/go/map', { ref: '<bad>' });
    check('a malformed ref is dropped', calls[0] && calls[0].body.get('client_reference_id') === null);
    calls = [];
    r = await post('/guide/go/map', { ref: 'guide-page' }, { 'user-agent': UA, origin: 'https://evil.test', 'content-type': 'application/x-www-form-urlencoded' });
    check('a POST from another site opens no session', r.status === 303 && r.headers.get('location') === 'https://thebookandme.com/guide/' && calls.length === 0);
    r = await post('/guide/go/map', { ref: 'guide-page' }, { 'user-agent': UA, 'content-type': 'application/x-www-form-urlencoded' });
    check('a POST with no Origin, Sec-Fetch-Site or Referer opens no session', r.status === 303 && calls.length === 0);
    r = await post('/guide/go/map', { ref: 'guide-page' }, { 'user-agent': UA, 'sec-fetch-site': 'same-origin', 'content-type': 'application/x-www-form-urlencoded' });
    check('a same-origin POST known by Sec-Fetch-Site opens a session', calls.length === 1, 'calls=' + calls.length);
    calls = [];
    r = await post('/guide/go/enoch', { ref: 'guide-page-enoch' }, site, env2);
    check('without STRIPE_SECRET_KEY the buyer goes on to the Enoch Payment Link, ref kept',
      r.status === 303 && r.headers.get('location') === 'https://buy.stripe.com/9B68wOePPgKI11Uexv5c40D?client_reference_id=guide-page-enoch' && calls.length === 0,
      r.headers.get('location'));
    global.fetch = async () => new Response('{"error":{}}', { status: 401 });
    r = await post('/guide/go/map', { ref: 'guide-page' });
    check('if Stripe refuses, the buyer goes on to the map Payment Link',
      r.status === 303 && r.headers.get('location') === 'https://buy.stripe.com/fZuaEW6jjcusdOGahf5c40C?client_reference_id=guide-page', r.headers.get('location'));
    global.fetch = async () => { throw new Error('offline'); };
    r = await post('/guide/go/map', {});
    check('if Stripe is unreachable, the buyer goes on to the map Payment Link',
      r.status === 303 && r.headers.get('location') === 'https://buy.stripe.com/fZuaEW6jjcusdOGahf5c40C');
    global.fetch = async (u, init) => {
      calls.push({ u: String(u), auth: init.headers.authorization, body: new URLSearchParams(init.body) });
      return new Response(JSON.stringify({ url: 'https://checkout.stripe.com/c/pay/cs_live_fake' }), { status: 200 });
    };
    calls = [];
    g = await go('/guide/go/dead?ref=guide-page-dead', browser, keyed);
    html = await g.text();
    check('GET /guide/go/dead opens no session and shows the continue page at $3',
      g.status === 200 && calls.length === 0 && html.includes('<form method="post" action="/guide/go/dead">') &&
      html.includes('Where Do the Dead Go? ($3)'), g.status + ' calls=' + calls.length);
    calls = [];
    r = await post('/guide/go/dead', { ref: 'guide-page-dead' });
    c = calls[0];
    check('a buy-button POST for Where Do the Dead Go? uses the $3 dead price and choice guide-dead',
      r.status === 200 && c && c.body.get('line_items[0][price]') === 'price_1Ur7mZCJ8WGcNSoKS3mpubAg' &&
      c.body.get('metadata[project]') === 'thebookandme-guide' && c.body.get('metadata[choice]') === 'guide-dead' &&
      c.body.get('payment_intent_data[metadata][choice]') === 'guide-dead' && c.body.get('client_reference_id') === 'guide-page-dead' &&
      c.body.get('cancel_url') === 'https://thebookandme.com/guide/' &&
      c.body.get('success_url') === 'https://thebookandme.com/guide/download/?session_id={CHECKOUT_SESSION_ID}', c && c.body.toString());
    calls = [];
    r = await post('/guide/go/dead', { ref: 'guide-page-dead' }, site, env2);
    check('without STRIPE_SECRET_KEY the buyer goes on to the dead packet Payment Link, ref kept',
      r.status === 303 && r.headers.get('location') === 'https://buy.stripe.com/6oUcN43772TS5iablj5c40E?client_reference_id=guide-page-dead' && calls.length === 0,
      r.headers.get('location'));
    global.fetch = async (u, init) => {
      calls.push({ u: String(u), auth: init.headers.authorization, body: new URLSearchParams(init.body) });
      return new Response(JSON.stringify({ url: 'https://checkout.stripe.com/c/pay/cs_live_fake' }), { status: 200 });
    };
    calls = [];
    g = await go('/guide/go/worship?ref=guide-page-worship', browser, keyed);
    html = await g.text();
    check('GET /guide/go/worship opens no session and shows the continue page at $2',
      g.status === 200 && calls.length === 0 && html.includes('<form method="post" action="/guide/go/worship">') &&
      html.includes('They Hated the Worship ($2)'), g.status + ' calls=' + calls.length + ' ' + html.slice(0, 400));
    calls = [];
    r = await post('/guide/go/worship', { ref: 'guide-page-worship' });
    c = calls[0];
    check('a buy-button POST for They Hated the Worship uses the $2 worship price and choice guide-worship',
      r.status === 200 && c && c.body.get('line_items[0][price]') === 'price_1UrA0mCJ8WGcNSoKPIDQL4BH' &&
      c.body.get('metadata[project]') === 'thebookandme-guide' && c.body.get('metadata[choice]') === 'guide-worship' &&
      c.body.get('payment_intent_data[metadata][choice]') === 'guide-worship' && c.body.get('client_reference_id') === 'guide-page-worship' &&
      c.body.get('cancel_url') === 'https://thebookandme.com/guide/' &&
      c.body.get('success_url') === 'https://thebookandme.com/guide/download/?session_id={CHECKOUT_SESSION_ID}', c && c.body.toString());
    calls = [];
    r = await post('/guide/go/worship', { ref: 'guide-page-worship' }, site, env2);
    check('without STRIPE_SECRET_KEY the buyer goes on to the worship packet Payment Link, ref kept',
      r.status === 303 && r.headers.get('location') === 'https://buy.stripe.com/00weVcdLLfGEfWO8975c40F?client_reference_id=guide-page-worship' && calls.length === 0,
      r.headers.get('location'));
    global.fetch = realFetch;
  }

  // ---- the deployed entry point hands everything else to the static site
  {
    const env2 = { ASSETS: { fetch: async () => new Response('static') } };
    const res = await W.default.fetch(new Request(ORIGIN + '/read/genesis/1/'), env2);
    check('non-API requests go straight to the static site', await res.text() === 'static');
    const res2 = await W.default.fetch(new Request(ORIGIN + '/api/me'), env2);
    check('/api with no database configured says so', res2.status === 503 && (await res2.json()).error === 'accounts_not_configured');
  }
}

async function main() {
  const W = await import(pathToFileURL(path.join(__dirname, '..', 'worker', 'worker.js')).href);
  await suite('worker, in-memory store', W, () => new W.MemoryStore());

  {
    const st = new W.MemoryStore();
    const h = W.createHandler({ store: () => st, now: () => Date.now() });
    const mk = (b) => new Request('https://thebookandme.test/api/event',
      { method: 'POST', body: b, headers: { 'content-type': 'text/plain' } });
    let r = await h(mk(JSON.stringify({ e: 'guide_click', s: 'place-mount-carmel' })), {});
    check('a guide click is counted, with nothing about the person',
          r.status === 204 && st.events && [...st.events.keys()][0].endsWith('|guide_click|place-mount-carmel'));
    r = await h(mk(JSON.stringify({ e: 'purchase', s: 'guide-page' })), {});
    check('an event that is not a click is refused (a sale is never counted here)', r.status === 400);
    r = await h(mk(JSON.stringify({ e: 'buy_click', s: '<b>x</b>' })), {});
    check('a malformed source is refused', r.status === 400);
  }

  {
    const st = new W.MemoryStore();
    const h = W.createHandler({ store: () => st, now: () => Date.now() });
    const mk = (b) => new Request('https://thebookandme.test/api/event',
      { method: 'POST', body: b, headers: { 'content-type': 'text/plain', 'cf-connecting-ip': '203.0.113.9' } });
    for (const [e, src] of [['home_chip', 'enoch'], ['home_chip', 'enoch'], ['home_chip', 'journeys-paul'],
                            ['support_click', 'home'], ['guide_click', 'home'], ['checkout_click', 'friend'],
                            ['listen_play', 'genesis-0'], ['podcast_click', 'apple']]) {
      await h(mk(JSON.stringify({ e, s: src })), {});
    }
    const tot = (name, src) => [...(st.events || new Map())].filter(([k]) => k.endsWith('|' + name + '|' + src)).reduce((a, [, n]) => a + n, 0);
    check('journey clicks are counted by event and choice',
          tot('home_chip', 'enoch') === 2 && tot('home_chip', 'journeys-paul') === 1 &&
          tot('support_click', 'home') === 1 && tot('checkout_click', 'friend') === 1 &&
          tot('listen_play', 'genesis-0') === 1 && tot('podcast_click', 'apple') === 1);
    let r = await h(mk(JSON.stringify({ e: 'email_signup', s: 'home' })), {});
    check('a page cannot report a signup itself (the worker counts those)', r.status === 400);
    r = await h(mk(JSON.stringify({ e: 'home_chip', s: 'reader@example.com' })), {});
    check('a source that looks like an address or anything but a short slug is refused', r.status === 400);
    const kept = JSON.stringify([...(st.events || new Map()).keys(), ...(st.rate || new Map()).keys()]);
    check('nothing about the person is stored: no IP, no address', !kept.includes('203.0.113.9') && !kept.includes('@'));

    const post = (p, body, origin = 'https://thebookandme.test') => h(new Request('https://thebookandme.test' + p,
      { method: 'POST', body: typeof body === 'string' ? body : JSON.stringify(body),
        headers: { origin, 'content-type': typeof body === 'string' ? 'application/x-www-form-urlencoded' : 'application/json' } }), {});
    await post('/api/subscribe', 'email=one%40example.com&from=home&website=', );
    await post('/api/subscribe', 'email=one%40example.com&from=home');
    await post('/api/subscribe', { email: 'two@example.com', from: '/enoch-reading-plan/' });
    check('each new weekly-email signup adds one anonymous count for its page; a repeat adds none',
          tot('email_signup', 'home') === 1 && tot('email_signup', 'enoch-reading-plan') === 1 && st.subscribers.size === 2);
    for (const [from, src] of [['/places/', 'places'], ['/places/athens/', 'places-athens'],
                               ['/enoch/quoted-in-the-bible/', 'enoch-quoted-in-the-bible'],
                               ['/journeys/paul/', 'journeys-paul']]) {
      await post('/api/subscribe', 'email=' + encodeURIComponent(src + '@example.com') + '&from=' + encodeURIComponent(from) + '&website=');
    }
    check('signups from the places, quoted-Enoch and Paul pages are counted under their own page',
          ['places', 'places-athens', 'enoch-quoted-in-the-bible', 'journeys-paul'].every(src => tot('email_signup', src) === 1) &&
          st.subscribers.size === 6);

    const wenv = { WEEKLY_SECRET: 'sekrit' };
    const get = (q, auth) => h(new Request('https://thebookandme.test/api/events' + q,
      { headers: auth ? { authorization: auth } : {} }), wenv);
    r = await get('?days=7');
    check('the event summary refuses a request with no secret', r.status === 401);
    r = await get('?days=7', 'Bearer nope');
    check('the event summary refuses a wrong secret', r.status === 401);
    r = await get('?days=7', 'Bearer sekrit');
    const j = await r.json();
    check('with the secret it returns daily totals only',
          r.status === 200 && j.totals.home_chip === 3 && j.totals.email_signup === 6 &&
          j.rows.every(x => Object.keys(x).sort().join() === 'day,n,name,src') &&
          !JSON.stringify(j).includes('@') && !JSON.stringify(j).includes('203.0.113.9'), JSON.stringify(j));
    r = await h(new Request('https://thebookandme.test/api/events'), { WEEKLY_SECRET: '' });
    check('with no secret configured the summary stays closed', r.status === 401);

    const broken = { countEvent: async () => { throw new Error('d1 down'); }, hit: async () => 1 };
    const hb = W.createHandler({ store: () => broken, now: () => Date.now() });
    r = await hb(mk(JSON.stringify({ e: 'home_chip', s: 'enoch' })), {});
    check('a storage failure is swallowed: the click still gets 204', r.status === 204);
    const hn = W.createHandler({ store: () => null, now: () => Date.now() });
    r = await hn(mk(JSON.stringify({ e: 'checkout_click', s: 'friend' })), {});
    check('with no database a click is ignored quietly', r.status === 204);
  }



  // ---- /podcast.xml: the daily podcast starts again at Genesis 1 on 24 Dec 2026,
  //      one episode a day, and every earlier episode stays as it was.
  {
    const fs = require('fs');
    const feedPath = path.join(__dirname, '..', 'docs', 'podcast.xml');
    let feed = fs.existsSync(feedPath) ? fs.readFileSync(feedPath, 'utf8') : null;
    if (!feed) {
      const item = (n, slug) => '<item>\n<title>Genesis ' + n + '</title>\n<link>https://thebookandme.com/read/genesis/' + slug + '/</link>\n' +
        '<guid isPermaLink="true">https://thebookandme.com/read/genesis/' + slug + '/</guid>\n<pubDate>Fri, 06 Sep 2019 12:00:00 +0000</pubDate>\n' +
        '<enclosure url="https://op3.dev/e/archive.org/download/the-book-read-aloud/genesis/' + (n - 1) + '.m4a" length="1" type="audio/mp4"/>\n' +
        '<itunes:episode>' + n + '</itunes:episode>\n</item>\n';
      feed = '<rss><channel>\n<lastBuildDate>Sat, 12 Dec 2026 12:00:00 +0000</lastBuildDate>\n' + item(1, '1') + item(2, '2') + item(3, '3') + '</channel>\n</rss>\n';
    }
    const total = (feed.match(/<item>/g) || []).length;
    const env3 = { ASSETS: { fetch: async () => new Response(feed, { status: 200, headers: { 'content-type': 'application/xml', etag: '"x"' } }) } };
    const realNow = Date.now;
    const at = async (iso, method = 'GET') => {
      Date.now = () => Date.parse(iso);
      try { return await W.default.fetch(new Request('https://thebookandme.com/podcast.xml', { method }), env3); }
      finally { Date.now = realNow; }
    };
    const guids = (x) => [...x.matchAll(/<guid[^>]*>([^<]*)<\/guid>/g)].map(m => m[1]);
    const before = guids(feed);
    let r = await at('2026-12-24T11:59:00Z');
    check('podcast: before 12:00 UTC on 24 Dec the feed is unchanged', (await r.text()) === feed);
    r = await at('2026-12-24T17:30:00Z');
    const day1 = await r.text();
    const g1 = guids(day1);
    check('podcast: on 24 Dec one new episode is added', g1.length === total + 1, String(g1.length));
    check('podcast: every earlier episode is kept, in order', JSON.stringify(g1.slice(0, total)) === JSON.stringify(before));
    check('podcast: the new episode is Genesis 1 with a new GUID', g1[total] === before[0] + '#again-2026-12-24' && !before.includes(g1[total]));
    check('podcast: the new episode is dated 24 Dec 2026 12:00 UTC', day1.includes('<pubDate>Thu, 24 Dec 2026 12:00:00 +0000</pubDate>'));
    check('podcast: the new episode uses the recorded Genesis 1 audio', day1.lastIndexOf('the-book-read-aloud/genesis/0.m4a') > day1.indexOf('#again-2026-12-24') - 400);
    check('podcast: no stale etag on the changed feed', !r.headers.get('etag'));
    r = await at('2026-12-25T11:00:00Z');
    check('podcast: still one new episode before 12:00 UTC on 25 Dec', guids(await r.text()).length === total + 1);
    r = await at('2026-12-25T12:00:00Z');
    const g2 = guids(await r.text());
    check('podcast: Genesis 2 joins on 25 Dec', g2.length === total + 2 && g2[total + 1] === before[1] + '#again-2026-12-24');
    r = await at('2026-12-26T18:00:00Z', 'HEAD');
    check('podcast: HEAD answers 200 with no body', r.status === 200 && (await r.text()) === '');
    const other = await W.default.fetch(new Request('https://thebookandme.com/podcast.xml', { method: 'POST' }), env3);
    check('podcast: other methods pass straight through', (await other.text()) === feed);
    const page = await W.default.fetch(new Request('https://thebookandme.com/podcast/'), { ASSETS: { fetch: async () => new Response('static page') } });
    check('podcast: other paths still come from the static files', (await page.text()) === 'static page');
  }

  let sqlite = null;
  try { sqlite = require('node:sqlite'); } catch (e) { /* older Node */ }
  if (sqlite) {
    const sql = require('fs').readFileSync(path.join(__dirname, '..', 'migrations', '0001_accounts.sql'), 'utf8');
    await suite('worker, D1 store on SQLite (migration applied as shipped)', W,
                () => new W.D1Store(d1Shim(sqlite.DatabaseSync, sql)));
  } else {
    console.log('\nworker, D1 store: skipped (needs node:sqlite, Node 22.13 or newer)');
  }

  console.log(`\n${passed} passed, ${failed.length} failed`);
  if (failed.length) { failed.forEach(f => console.log('  . ' + f)); process.exit(1); }
}
main().catch(e => { console.error(e); process.exit(1); });
