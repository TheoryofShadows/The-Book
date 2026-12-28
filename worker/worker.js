/* The Book and Me -- optional reader accounts.
 *
 * One file, no dependencies, no build step: it is deployed as the Pages
 * "advanced mode" worker (_worker.js) and answers /api/*; every other request
 * is handed straight to the static site (env.ASSETS), so nothing about the
 * reader changes for somebody who never signs in.
 *
 * What it does:
 *   - sign-in by an emailed one-time link (no passwords exist anywhere)
 *   - a session in an HttpOnly cookie that only /api/* ever receives
 *   - per-item, last-write-wins sync of the reader's own data
 *   - export of everything held, and deletion of all of it
 *   - the "a new chapter every week" email list: POST /api/subscribe and
 *     /api/unsubscribe, stored in the subscribers table (0002_subscribers.sql)
 *   - Stripe reader-support webhooks: POST /api/stripe/webhook, stored in
 *     support_payments after the signature is checked (0004_support_payments.sql)
 *
 * Bindings it reads (all optional except DB when it is used for real):
 *   DB              a D1 database (see migrations/0001_accounts.sql)
 *   RESEND_API_KEY  secret; sends the sign-in email through Resend
 *   EMAIL           a Cloudflare Email Service `send_email` binding (alternative)
 *   MAIL_FROM       "Name <address@domain>" for the sign-in email
 *   SITE_ORIGIN     e.g. https://thebookandme.com ; defaults to the request's origin
 *   MAIL_DAILY_CAP  most emails per day, whole site, sign-in and weekly together
 *                   (default 80; never above Resend's free 100 a day)
 *   WEEKLY_SECRET   secret; signs the unsubscribe links and is the password the
 *                   scheduler (.github/workflows/weekly-email.yml) sends to /api/weekly/run
 *   STRIPE_WEBHOOK_SECRET  secret; verifies Stripe signatures on /api/stripe/webhook
 *   AUTH_DEV_MODE   "1" returns the link in the response -- honoured ONLY on localhost
 */

/* Clicks a page may report to POST /api/event. email_signup is not here: the
   worker counts that itself when a signup is stored. */
export const EVENT_NAMES = new Set(["guide_click", "buy_click", "home_chip",
  "support_click", "checkout_click", "listen_play", "podcast_click"]);

export const LIMITS = {
  eventsPerIpPerHour: 30,
  tokenTtlMs: 15 * 60 * 1000,
  sessionTtlMs: 30 * 24 * 3600 * 1000,
  tombstoneMs: 90 * 24 * 3600 * 1000,
  bodyBytes: 1024 * 1024,
  changesPerSync: 500,
  valueBytes: 32 * 1024,
  itemsPerUser: 3000,
  perEmailPerHour: 5,
  perIpPerHour: 15,
  dailyMailCap: 80,
  skewMs: 60 * 1000
};

const SESSION_COOKIE = "tbm_session";
const KEY_OK = /^(?:last|saved:[^\s]{1,160}|diary:[^\s]{1,160}|set:[a-z0-9-]{1,40})$/;
const EMAIL_OK = /^[^\s@<>"',;:]+@[^\s@<>"',;:]+\.[^\s@<>"',;:]+$/;

/* ---------------------------------------------------------------- crypto */

const enc = new TextEncoder();

function b64url(bytes) {
  let s = "";
  for (let i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function randomToken(bytes) {
  const b = new Uint8Array(bytes || 32);
  crypto.getRandomValues(b);
  return b64url(b);
}

export async function sha256(text) {
  const d = await crypto.subtle.digest("SHA-256", enc.encode(text));
  return b64url(new Uint8Array(d));
}

function hexOf(buf) {
  return [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, "0")).join("");
}

function timingSafeEqual(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

/* Stripe-Signature: t=<unix>,v1=<hex hmac sha256 of t + '.' + raw body>.
   Rejects a stamp more than 5 minutes off, and any header that does not
   carry a matching v1. */
export async function verifyStripeSignature(raw, header, secret, nowMs) {
  if (!raw || !header || !secret) return false;
  let ts = "", v1s = [];
  for (const part of String(header).split(",")) {
    const i = part.indexOf("=");
    if (i < 0) continue;
    const k = part.slice(0, i).trim(), v = part.slice(i + 1).trim();
    if (k === "t") ts = v;
    else if (k === "v1") v1s.push(v);
  }
  if (!/^[0-9]+$/.test(ts) || !v1s.length) return false;
  const t = Number(ts);
  const now = Math.floor((nowMs || Date.now()) / 1000);
  if (Math.abs(now - t) > 300) return false;
  const key = await crypto.subtle.importKey(
    "raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = hexOf(await crypto.subtle.sign("HMAC", key, enc.encode(ts + "." + raw)));
  return v1s.some(v => timingSafeEqual(v, sig));
}

const SUPPORT_CHOICES = new Set(["friend", "supporter", "founding", "once-5", "once-10", "once-25"]);
/* The Bible Geography Map Guide: a $3 PDF sold through its own Stripe Payment
   Link, tagged metadata[project]=thebookandme-guide, choice=guide. Its sales are
   recorded in the same table as support payments (no email, name or card), and
   the buyer is sent the download link once. The PDF itself is not in this
   repository: tools/deploy_cloudflare.py copies it into the deploy under a
   random path and writes that path over the placeholder below. Until that has
   happened the download answers guide_not_configured rather than a broken file. */
const GUIDE_PROJECT = "thebookandme-guide";
const GUIDE_ASSET_PATH = "__GUIDE_ASSET_PATH__";
const GUIDE_FILENAME = "Bible-Geography-Map-Guide.pdf";
const ENOCH_CHOICE = "guide-enoch";
const ENOCH_ASSET_PATH = "__ENOCH_ASSET_PATH__";
const ENOCH_FILENAME = "The-Book-of-Enoch-Study-and-Timeline-Companion.pdf";
const DEAD_CHOICE = "guide-dead";
const DEAD_ASSET_PATH = "__DEAD_ASSET_PATH__";
const DEAD_FILENAME = "Where-Do-the-Dead-Go-Chronological-Study-Packet.pdf";
const WORSHIP_CHOICE = "guide-worship";
const WORSHIP_ASSET_PATH = "__WORSHIP_ASSET_PATH__";
const WORSHIP_FILENAME = "They-Hated-the-Worship-For-Pastors-Sermon-Packet.pdf";
const KNOWN_CHOICES = new Set([...SUPPORT_CHOICES, "guide", ENOCH_CHOICE, DEAD_CHOICE, WORSHIP_CHOICE]);

export function isGuideEvent(obj) {
  const meta = (obj && obj.metadata) || {};
  return meta.project === GUIDE_PROJECT;
}

export function guideMessage(sessionId, choice) {
  const name = choice === ENOCH_CHOICE
    ? "The Book of Enoch Study & Timeline Companion"
    : choice === DEAD_CHOICE ? "Where Do the Dead Go? Chronological Study Packet"
    : choice === WORSHIP_CHOICE ? "They Hated the Worship — For Pastors Sermon Packet" : "Bible Geography Map Guide";
  const link = "https://thebookandme.com/guide/download/?session_id=" + encodeURIComponent(sessionId);
  const text = "Thank you for buying the " + name + ".\n\n" +
    "Download it here. The link keeps working, so keep this email:\n" + link + "\n\n" +
    "Stripe sends your payment receipt separately.\n\n" +
    "The library at thebookandme.com stays free for everyone. Thank you for helping keep it going.\n\n" +
    "The Book and Me\nhello@thebookandme.com\n";
  const html = "<p>Thank you for buying the <strong>" + name + "</strong>.</p>" +
    "<p><a href=\"" + link + "\">Download your guide</a>. The link keeps working, so keep this email.</p>" +
    "<p>Stripe sends your payment receipt separately.</p>" +
    "<p>The library at thebookandme.com stays free for everyone. Thank you for helping keep it going.</p>" +
    "<p>The Book and Me<br>hello@thebookandme.com</p>";
  return { subject: "Your " + name, text, html };
}

export function isBookSupportEvent(obj) {
  if (!obj || typeof obj !== "object") return false;
  const meta = obj.metadata || {};
  if (meta.project === "thebookandme-support") return true;
  if (SUPPORT_CHOICES.has(String(meta.choice || ""))) return true;
  return false;
}

export function paymentFromStripeEvent(event, nowMs) {
  const obj = (event && event.data && event.data.object) || {};
  const type = event && event.type;
  const meta = obj.metadata || {};
  let sessionId = "", invoiceId = "", amount = null, currency = "", mode = "", choice = meta.choice || "";
  if (type === "checkout.session.completed") {
    sessionId = obj.id || "";
    amount = typeof obj.amount_total === "number" ? obj.amount_total : null;
    currency = obj.currency || "";
    mode = obj.mode || "";
  } else if (type === "invoice.paid") {
    invoiceId = obj.id || "";
    sessionId = (obj.parent && obj.parent.subscription_details &&
      obj.parent.subscription_details.metadata &&
      obj.parent.subscription_details.metadata.session_id) || obj.subscription || "";
    // Checkout session id, if Stripe included it on the invoice.
    if (typeof obj.subscription === "string" && obj.subscription.indexOf("cs_") === 0) {
      sessionId = obj.subscription;
    }
    const details = obj.subscription_details && obj.subscription_details.metadata;
    if (!choice && details && details.choice) choice = details.choice;
    amount = typeof obj.amount_paid === "number" ? obj.amount_paid : null;
    currency = obj.currency || "";
    mode = "subscription";
  } else {
    return null;
  }
  return {
    event_id: event.id,
    created_at: nowMs,
    type,
    session_id: typeof sessionId === "string" && sessionId.indexOf("cs_") === 0 ? sessionId : (type === "checkout.session.completed" ? sessionId : ""),
    invoice_id: invoiceId || "",
    amount_cents: amount,
    currency: currency ? String(currency).toLowerCase() : "",
    livemode: event.livemode ? 1 : 0,
    choice: KNOWN_CHOICES.has(String(choice)) ? String(choice) : "",
    mode
  };
}

const PAYMENTS_TABLES = [
  "CREATE TABLE IF NOT EXISTS support_payments (" +
    "event_id TEXT PRIMARY KEY, created_at INTEGER NOT NULL, type TEXT NOT NULL, " +
    "session_id TEXT, invoice_id TEXT, amount_cents INTEGER, currency TEXT, " +
    "livemode INTEGER NOT NULL, choice TEXT, mode TEXT)",
  "CREATE INDEX IF NOT EXISTS support_payments_session ON support_payments(session_id)"
];

/* ----------------------------------------------------------------- stores */

/* The storage the handler talks to. Two implementations of one interface:
   D1 for real, and a Map for tests and local development. */

export class D1Store {
  constructor(db) { this.db = db; }

  async hit(key, bucket) {
    const r = await this.db.prepare(
      "INSERT INTO rate(k,bucket,n) VALUES(?1,?2,1) " +
      "ON CONFLICT(k,bucket) DO UPDATE SET n=n+1 RETURNING n").bind(key, bucket).first();
    return r ? r.n : 1;
  }
  async purge(now) {
    await this.db.batch([
      this.db.prepare("DELETE FROM login_tokens WHERE expires_at < ?1").bind(now),
      this.db.prepare("DELETE FROM sessions WHERE expires_at < ?1").bind(now),
      this.db.prepare("DELETE FROM rate WHERE bucket < ?1").bind(Math.floor(now / 3600000) - 48),
      this.db.prepare("DELETE FROM items WHERE d = 1 AND srv < ?1").bind(now - LIMITS.tombstoneMs)
    ]);
  }
  async putToken(hash, email, created, expires) {
    await this.db.prepare("INSERT INTO login_tokens(hash,email,created_at,expires_at) VALUES(?1,?2,?3,?4)")
      .bind(hash, email, created, expires).run();
  }
  async takeToken(hash, now) {
    const r = await this.db.prepare(
      "DELETE FROM login_tokens WHERE hash = ?1 AND expires_at > ?2 RETURNING email")
      .bind(hash, now).first();
    return r ? r.email : null;
  }
  async upsertUser(email, now, newId) {
    await this.db.prepare(
      "INSERT INTO users(id,email,created_at,last_seen) VALUES(?1,?2,?3,?3) " +
      "ON CONFLICT(email) DO UPDATE SET last_seen = ?3").bind(newId, email, now).run();
    return this.db.prepare("SELECT id,email FROM users WHERE email = ?1").bind(email).first();
  }
  async getUser(id) {
    return this.db.prepare("SELECT id,email,created_at FROM users WHERE id = ?1").bind(id).first();
  }
  async putSession(hash, userId, created, expires) {
    await this.db.prepare("INSERT INTO sessions(hash,user_id,created_at,expires_at) VALUES(?1,?2,?3,?4)")
      .bind(hash, userId, created, expires).run();
  }
  async getSession(hash, now) {
    return this.db.prepare(
      "SELECT user_id,created_at,expires_at FROM sessions WHERE hash = ?1 AND expires_at > ?2")
      .bind(hash, now).first();
  }
  async extendSession(hash, expires) {
    await this.db.prepare("UPDATE sessions SET expires_at = ?2 WHERE hash = ?1").bind(hash, expires).run();
  }
  async delSession(hash) {
    await this.db.prepare("DELETE FROM sessions WHERE hash = ?1").bind(hash).run();
  }
  async countItems(userId) {
    const r = await this.db.prepare("SELECT COUNT(*) AS n FROM items WHERE user_id = ?1").bind(userId).first();
    return r ? r.n : 0;
  }
  /* One statement for the whole batch (D1's free plan allows 50 queries per
     request). A change is applied only if it is newer than what is held. */
  async upsertItems(userId, changes, now) {
    if (!changes.length) return;
    await this.db.prepare(
      "INSERT INTO items(user_id,k,v,t,d,srv) " +
      "SELECT ?1, json_extract(value,'$.k'), json_extract(value,'$.v'), " +
      "json_extract(value,'$.t'), json_extract(value,'$.d'), ?2 FROM json_each(?3) WHERE true " +
      "ON CONFLICT(user_id,k) DO UPDATE SET v = excluded.v, t = excluded.t, d = excluded.d, " +
      "srv = excluded.srv WHERE excluded.t > items.t")
      .bind(userId, now, JSON.stringify(changes)).run();
  }
  async itemsSince(userId, since) {
    const r = await this.db.prepare(
      "SELECT k,v,t,d FROM items WHERE user_id = ?1 AND srv > ?2 ORDER BY srv LIMIT 3500")
      .bind(userId, since).all();
    return r.results || [];
  }
  async allItems(userId) {
    const r = await this.db.prepare(
      "SELECT k,v,t,d FROM items WHERE user_id = ?1 AND d = 0 ORDER BY k").bind(userId).all();
    return r.results || [];
  }
  /* The weekly-chapter list. The table is made here, if it is missing, so the
     list works on the database production already has without a migration
     being applied by hand. Signing up twice keeps the first date. */
  async subscribe(email, now, source) {
    await this.db.prepare("CREATE TABLE IF NOT EXISTS subscribers (email TEXT PRIMARY KEY, created_at INTEGER NOT NULL, source TEXT)").run();
    const had = await this.db.prepare("SELECT 1 AS x FROM subscribers WHERE email = ?1").bind(email).first();
    await this.db.prepare("INSERT INTO subscribers(email,created_at,source) VALUES(?1,?2,?3) " +
      "ON CONFLICT(email) DO NOTHING").bind(email, now, source).run();
    return !had;
  }
  /* Daily totals of the anonymous events, for the Sunday numbers
     (GET /api/events, WEEKLY_SECRET). Aggregates only: day, name, page, count. */
  async eventTotals(since) {
    await this.db.prepare("CREATE TABLE IF NOT EXISTS events (day TEXT NOT NULL, name TEXT NOT NULL, src TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (day, name, src))").run();
    const r = await this.db.prepare("SELECT day, name, src, n FROM events WHERE day >= ?1 ORDER BY day, name, src").bind(since).all();
    return (r && r.results) || [];
  }
  /* Anonymous click totals (see docs/assets/track.js): one row per day,
     event and source page. Made here, IF NOT EXISTS, like subscribers. */
  async countEvent(day, name, src) {
    await this.db.batch([
      this.db.prepare("CREATE TABLE IF NOT EXISTS events (day TEXT NOT NULL, name TEXT NOT NULL, src TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (day, name, src))"),
      this.db.prepare("INSERT INTO events(day,name,src,n) VALUES(?1,?2,?3,1) " +
        "ON CONFLICT(day,name,src) DO UPDATE SET n = n + 1").bind(day, name, src)
    ]);
  }
  async unsubscribe(email) {
    await this.db.batch(WEEKLY_TABLES.map(t => this.db.prepare(t)).concat([
      this.db.prepare("DELETE FROM subscribers WHERE email = ?1").bind(email),
      this.db.prepare("DELETE FROM subscriber_progress WHERE email = ?1").bind(email)
    ]));
  }
  /* The weekly send. Who is due: signed up before this week's send began and
     not yet sent anything since it began. pos is the next chapter's index. */
  async weeklyDue(weekStart, limit) {
    await this.db.batch(WEEKLY_TABLES.map(t => this.db.prepare(t)));
    const r = await this.db.prepare(
      "SELECT s.email AS email, COALESCE(p.pos, 0) AS pos FROM subscribers s " +
      "LEFT JOIN subscriber_progress p ON p.email = s.email " +
      "WHERE s.created_at < ?1 AND (p.last_sent IS NULL OR p.last_sent < ?1) " +
      "ORDER BY s.created_at, s.email LIMIT ?2").bind(weekStart, limit).all();
    return r.results || [];
  }
  async weeklyCount() {
    await this.db.batch(WEEKLY_TABLES.map(t => this.db.prepare(t)));
    const r = await this.db.prepare("SELECT COUNT(*) AS n FROM subscribers").first();
    return r ? r.n : 0;
  }
  /* One statement for the whole list, so a send of any size stays inside
     D1's 50 queries per request. sent is [{email, pos}] with pos the NEXT index. */
  async weeklyMarkSent(sent, now) {
    if (!sent.length) return;
    await this.db.prepare(
      "INSERT INTO subscriber_progress(email,pos,last_sent) " +
      "SELECT json_extract(value,'$.email'), json_extract(value,'$.pos'), ?1 FROM json_each(?2) WHERE true " +
      "ON CONFLICT(email) DO UPDATE SET pos = excluded.pos, last_sent = excluded.last_sent")
      .bind(now, JSON.stringify(sent)).run();
  }
  async peek(key, bucket) {
    const r = await this.db.prepare("SELECT n FROM rate WHERE k = ?1 AND bucket = ?2").bind(key, bucket).first();
    return r ? r.n : 0;
  }
  async add(key, bucket, n) {
    if (!n) return;
    await this.db.prepare(
      "INSERT INTO rate(k,bucket,n) VALUES(?1,?2,?3) " +
      "ON CONFLICT(k,bucket) DO UPDATE SET n=n+?3").bind(key, bucket, n).run();
  }
  async monthSent(month) {
    await this.db.batch(WEEKLY_TABLES.map(t => this.db.prepare(t)));
    const r = await this.db.prepare("SELECT n FROM mail_month WHERE month = ?1").bind(month).first();
    return r ? r.n : 0;
  }
  async addMonth(month, n) {
    if (!n) return;
    await this.db.prepare("INSERT INTO mail_month(month,n) VALUES(?1,?2) " +
      "ON CONFLICT(month) DO UPDATE SET n=n+?2").bind(month, n).run();
  }
  async deleteUser(userId, email) {
    await this.db.batch([
      this.db.prepare("DELETE FROM items WHERE user_id = ?1").bind(userId),
      this.db.prepare("DELETE FROM sessions WHERE user_id = ?1").bind(userId),
      this.db.prepare("DELETE FROM login_tokens WHERE email = ?1").bind(email),
      this.db.prepare("DELETE FROM users WHERE id = ?1").bind(userId)
    ]);
  }
  async recordSupportPayment(row) {
    await this.db.batch(PAYMENTS_TABLES.map(s => this.db.prepare(s)));
    const r = await this.db.prepare(
      "INSERT INTO support_payments(event_id,created_at,type,session_id,invoice_id," +
      "amount_cents,currency,livemode,choice,mode) " +
      "VALUES(?1,?2,?3,?4,?5,?6,?7,?8,?9,?10) ON CONFLICT(event_id) DO NOTHING"
    ).bind(row.event_id, row.created_at, row.type, row.session_id || null,
           row.invoice_id || null, row.amount_cents, row.currency || null,
           row.livemode ? 1 : 0, row.choice || null, row.mode || null).run();
    // true only when this event was new, so a retried webhook sends no second email
    return !(r && r.meta && r.meta.changes === 0);
  }
  async getSupportPaymentBySession(sessionId) {
    await this.db.batch(PAYMENTS_TABLES.map(s => this.db.prepare(s)));
    return await this.db.prepare(
      "SELECT event_id, created_at, session_id, type, amount_cents, currency, choice, mode " +
      "FROM support_payments WHERE session_id = ?1 LIMIT 1").bind(sessionId).first();
  }
}

export class MemoryStore {
  constructor() {
    this.users = new Map(); this.tokens = new Map(); this.sessions = new Map();
    this.items = new Map(); this.rate = new Map(); this.subscribers = new Map();
    this.progress = new Map(); this.months = new Map(); this.payments = new Map();
  }
  async countEvent(day, name, src) {
    if (!this.events) this.events = new Map();
    const k = day + "|" + name + "|" + src;
    this.events.set(k, (this.events.get(k) || 0) + 1);
  }
  async subscribe(email, now, source) {
    if (this.subscribers.has(email)) return false;
    this.subscribers.set(email, { created_at: now, source });
    return true;
  }
  async eventTotals(since) {
    return [...(this.events || new Map())].map(([k, n]) => {
      const [day, name, src] = k.split("|");
      return { day, name, src, n };
    }).filter(r => r.day >= since).sort((a, b) => (a.day + a.name + a.src).localeCompare(b.day + b.name + b.src));
  }
  async unsubscribe(email) { this.subscribers.delete(email); this.progress.delete(email); }
  async weeklyDue(weekStart, limit) {
    return [...this.subscribers.entries()]
      .filter(([em, s]) => s.created_at < weekStart &&
        !(this.progress.has(em) && this.progress.get(em).last_sent >= weekStart))
      .sort((a, b) => a[1].created_at - b[1].created_at || (a[0] < b[0] ? -1 : 1))
      .slice(0, limit)
      .map(([em]) => ({ email: em, pos: this.progress.has(em) ? this.progress.get(em).pos : 0 }));
  }
  async weeklyCount() { return this.subscribers.size; }
  async weeklyMarkSent(sent, now) { for (const x of sent) this.progress.set(x.email, { pos: x.pos, last_sent: now }); }
  async peek(key, bucket) { return this.rate.get(key + "|" + bucket) || 0; }
  async add(key, bucket, n) { const k = key + "|" + bucket; this.rate.set(k, (this.rate.get(k) || 0) + n); }
  async monthSent(month) { return this.months.get(month) || 0; }
  async addMonth(month, n) { this.months.set(month, (this.months.get(month) || 0) + n); }
  async hit(key, bucket) {
    const k = key + "|" + bucket; const n = (this.rate.get(k) || 0) + 1; this.rate.set(k, n); return n;
  }
  async purge(now) {
    for (const [h, t] of this.tokens) if (t.expires_at < now) this.tokens.delete(h);
    for (const [h, s] of this.sessions) if (s.expires_at < now) this.sessions.delete(h);
  }
  async putToken(hash, email, created, expires) {
    this.tokens.set(hash, { email, created_at: created, expires_at: expires });
  }
  async takeToken(hash, now) {
    const t = this.tokens.get(hash);
    if (!t) return null;
    this.tokens.delete(hash);
    return t.expires_at > now ? t.email : null;
  }
  async upsertUser(email, now, newId) {
    let u = [...this.users.values()].find(x => x.email === email);
    if (!u) { u = { id: newId, email, created_at: now, last_seen: now }; this.users.set(u.id, u); }
    else u.last_seen = now;
    return { id: u.id, email: u.email };
  }
  async getUser(id) { return this.users.get(id) || null; }
  async putSession(hash, userId, created, expires) {
    this.sessions.set(hash, { user_id: userId, created_at: created, expires_at: expires });
  }
  async getSession(hash, now) {
    const s = this.sessions.get(hash);
    return s && s.expires_at > now ? { ...s } : null;
  }
  async extendSession(hash, expires) { const s = this.sessions.get(hash); if (s) s.expires_at = expires; }
  async delSession(hash) { this.sessions.delete(hash); }
  _mine(userId) { return [...this.items.entries()].filter(([k]) => k.startsWith(userId + "\n")); }
  async countItems(userId) { return this._mine(userId).length; }
  async upsertItems(userId, changes, now) {
    for (const c of changes) {
      const key = userId + "\n" + c.k;
      const have = this.items.get(key);
      if (!have || c.t > have.t) this.items.set(key, { k: c.k, v: c.v, t: c.t, d: c.d, srv: now });
    }
  }
  async itemsSince(userId, since) {
    return this._mine(userId).map(([, r]) => r).filter(r => r.srv > since)
      .sort((a, b) => a.srv - b.srv).map(r => ({ k: r.k, v: r.v, t: r.t, d: r.d }));
  }
  async allItems(userId) {
    return this._mine(userId).map(([, r]) => r).filter(r => !r.d)
      .sort((a, b) => (a.k < b.k ? -1 : 1)).map(r => ({ k: r.k, v: r.v, t: r.t, d: r.d }));
  }
  async deleteUser(userId, email) {
    for (const [k] of this._mine(userId)) this.items.delete(k);
    for (const [h, s] of this.sessions) if (s.user_id === userId) this.sessions.delete(h);
    for (const [h, t] of this.tokens) if (t.email === email) this.tokens.delete(h);
    this.users.delete(userId);
  }
  async recordSupportPayment(row) {
    if (this.payments.has(row.event_id)) return false;
    this.payments.set(row.event_id, row);
    return true;
  }
  async getSupportPaymentBySession(sessionId) {
    for (const row of this.payments.values()) {
      if (row.session_id === sessionId) return row;
    }
    return null;
  }
}

/* ------------------------------------------------------------------ mail */

/* Made here, IF NOT EXISTS, like the subscribers table: see
   migrations/0003_weekly.sql for what each holds. */
const WEEKLY_TABLES = [
  "CREATE TABLE IF NOT EXISTS subscribers (email TEXT PRIMARY KEY, created_at INTEGER NOT NULL, source TEXT)",
  "CREATE TABLE IF NOT EXISTS subscriber_progress (email TEXT PRIMARY KEY, pos INTEGER NOT NULL, last_sent INTEGER NOT NULL)",
  "CREATE TABLE IF NOT EXISTS mail_month (month TEXT PRIMARY KEY, n INTEGER NOT NULL)"
];

/* Resend's free plan: 100 emails a day, 3,000 a month, one batch call takes
   up to 100. The weekly send leaves room under the day's cap for sign-in
   links, and stops well short of the month. */
export const WEEKLY = {
  resendPerDay: 100,
  resendPerMonth: 3000,
  monthHeadroom: 200,
  signInReserve: 10,
  batch: 100,
  // Sunday 13:00 UTC (8 am US Eastern in winter, 9 am in summer), less an
  // hour's slack so a late or early cron still lands in the right week.
  anchor: Date.UTC(2026, 10, 1, 12, 0, 0),
  weekMs: 7 * 24 * 3600 * 1000
};

export function weekStart(t) {
  const k = Math.floor((t - WEEKLY.anchor) / WEEKLY.weekMs);
  return WEEKLY.anchor + k * WEEKLY.weekMs;
}

async function hmac(secret, text) {
  const key = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return b64url(new Uint8Array(await crypto.subtle.sign("HMAC", key, enc.encode(text))));
}

export async function unsubscribeToken(secret, email) {
  return (await hmac(secret, "unsubscribe:v1:" + email)).slice(0, 32);
}

function sameText(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

export function weeklyMessage(ch, link, unsubscribe, opts) {
  const test = opts && opts.test;
  const name = ch.title + (ch.part ? " \u00b7 " + ch.part : "");
  const subject = (test ? "[Test] " : "") + "This week's chapter: " + name;
  const footer = "You are getting this because this address signed up for \"A new chapter every week\" " +
    "at thebookandme.com. One email a week, nothing else.";
  const text =
    "This week's chapter from the Enoch reading plan: " + name + "\n\n" +
    "\u201c" + ch.excerpt + "\u201d\n\n" +
    "Read or listen to the whole chapter:\n" + link + "\n\n" +
    "-- \n" + footer + "\n" +
    "Unsubscribe (one click): " + unsubscribe + "\n" +
    "The Book and Me \u00b7 https://thebookandme.com/\n";
  const html =
    '<div style="font-family:Georgia,serif;font-size:17px;line-height:1.5;color:#222;max-width:560px">' +
    "<p>This week's chapter from the Enoch reading plan:</p>" +
    '<h2 style="font-size:21px;margin:0 0 12px">' + esc(name) + "</h2>" +
    '<blockquote style="margin:0 0 16px;padding-left:14px;border-left:3px solid #ccc">' + esc(ch.excerpt) + "</blockquote>" +
    '<p><a href="' + esc(link) + '">Read or listen to the whole chapter</a></p>' +
    '<hr style="border:0;border-top:1px solid #ddd;margin:24px 0 12px">' +
    '<p style="font-family:Arial,sans-serif;font-size:12px;color:#666">' + esc(footer) +
    ' <a href="' + esc(unsubscribe) + '" style="color:#666">Unsubscribe</a> (one click).<br>' +
    'The Book and Me &middot; <a href="https://thebookandme.com/" style="color:#666">thebookandme.com</a></p></div>';
  return { subject, text, html, headers: {
    "List-Unsubscribe": "<" + unsubscribe + ">",
    "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"
  } };
}

/* Up to 100 messages in one Resend call; [{to, msg}]. */
async function resendBatch(env, list) {
  const from = env.MAIL_FROM || "The Book and Me <login@thebookandme.com>";
  const r = await fetch("https://api.resend.com/emails/batch", {
    method: "POST",
    headers: { "Authorization": "Bearer " + env.RESEND_API_KEY, "Content-Type": "application/json" },
    body: JSON.stringify(list.map(x => ({ from, to: [x.to], subject: x.msg.subject, text: x.msg.text,
                                          html: x.msg.html, headers: x.msg.headers })))
  });
  if (!r.ok) throw new Error("resend " + r.status + " " + (await r.text()).slice(0, 200));
}

export function signInMessage(link) {
  const text =
    "Here is your sign-in link for The Book and Me:\n\n" + link + "\n\n" +
    "It works once and expires in 15 minutes. If you did not ask for it, ignore this " +
    "email -- nothing happens unless the link is opened.\n\n" +
    "Signing in is optional: it only keeps your saved verses, notes, diary and " +
    "reading place in step across your devices.\n";
  const html =
    "<p>Here is your sign-in link for <strong>The Book and Me</strong>:</p>" +
    '<p><a href="' + link + '">Sign in</a></p>' +
    "<p>It works once and expires in 15 minutes. If you did not ask for it, ignore this " +
    "email &mdash; nothing happens unless the link is opened.</p>" +
    "<p>Signing in is optional: it only keeps your saved verses, notes, diary and " +
    "reading place in step across your devices.</p>";
  return { subject: "Your sign-in link for The Book and Me", text, html };
}

/* Which way mail goes out, decided from the bindings that exist. Returns null
   when nothing is configured: the sign-in form then says so honestly instead of
   pretending an email is on its way. */
export function chooseMailer(env, opts) {
  const from = env.MAIL_FROM || "The Book and Me <login@thebookandme.com>";
  if (env.RESEND_API_KEY) {
    return { name: "resend", send: async (to, msg) => {
      const r = await fetch("https://api.resend.com/emails", {
        method: "POST",
        headers: { "Authorization": "Bearer " + env.RESEND_API_KEY, "Content-Type": "application/json" },
        body: JSON.stringify({ from, to: [to], subject: msg.subject, text: msg.text, html: msg.html })
      });
      if (!r.ok) throw new Error("resend " + r.status);
    } };
  }
  if (env.EMAIL && typeof env.EMAIL.send === "function") {
    return { name: "cloudflare-email", send: async (to, msg) => {
      await env.EMAIL.send({ from, to, subject: msg.subject, text: msg.text, html: msg.html });
    } };
  }
  if (env.AUTH_DEV_MODE === "1" && opts && opts.local) {
    return { name: "dev", dev: true, send: async () => {} };
  }
  return null;
}

/* ---------------------------------------------------------------- helpers */

const JSON_HEADERS = {
  "content-type": "application/json; charset=utf-8",
  "cache-control": "no-store",
  "x-content-type-options": "nosniff",
  "referrer-policy": "no-referrer",
  "content-security-policy": "default-src 'none'; frame-ancestors 'none'"
};

function json(status, body, extra) {
  return new Response(JSON.stringify(body), { status, headers: Object.assign({}, JSON_HEADERS, extra || {}) });
}

function noticePage(status, ok, message, heading) {
  const safe = String(message || "Thank you.").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const html = '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width, initial-scale=1">' +
    '<meta name="robots" content="noindex"><title>The Book and Me</title>' +
    '<link rel="stylesheet" href="/assets/app.css"></head><body><main id="main"><div class="wrap">' +
    "<h1>" + (heading || (ok ? "Signed up" : "Not yet")) + "</h1><p>" + safe + "</p>" +
    '<p><a class="chip" href="/enoch-reading-plan/">Enoch reading plan</a> <a class="chip" href="/">The Book</a></p>' +
    "</div></main></body></html>";
  return new Response(html, { status, headers: {
    "content-type": "text/html; charset=utf-8", "cache-control": "no-store",
    "x-content-type-options": "nosniff", "referrer-policy": "no-referrer",
    "content-security-policy": "default-src 'none'; style-src 'self'; frame-ancestors 'none'; form-action 'self'"
  } });
}

function isLocal(url) {
  return url.hostname === "localhost" || url.hostname === "127.0.0.1" || url.hostname === "[::1]";
}

function cookieValue(request, name) {
  const raw = request.headers.get("cookie") || "";
  for (const part of raw.split(/;\s*/)) {
    const i = part.indexOf("=");
    if (i > 0 && part.slice(0, i) === name) return part.slice(i + 1);
  }
  return null;
}

function sessionCookie(value, url, maxAge) {
  return SESSION_COOKIE + "=" + value + "; Max-Age=" + maxAge + "; Path=/api; HttpOnly; SameSite=Lax" +
    (isLocal(url) && url.protocol === "http:" ? "" : "; Secure");
}

async function readJson(request) {
  const len = Number(request.headers.get("content-length") || 0);
  if (len > LIMITS.bodyBytes) return { error: "too_large" };
  const ct = request.headers.get("content-type") || "";
  if (!/^application\/json\b/i.test(ct)) return { error: "bad_type" };
  const text = await request.text();
  if (text.length > LIMITS.bodyBytes) return { error: "too_large" };
  try { return { body: JSON.parse(text) }; } catch (e) { return { error: "bad_json" }; }
}

/* ---------------------------------------------------------------- handler */

export function createHandler(deps) {
  const now = deps.now || (() => Date.now());

  async function session(request, store) {
    const raw = cookieValue(request, SESSION_COOKIE);
    if (!raw || raw.length < 20 || raw.length > 200) return null;
    const hash = await sha256("session:" + raw);
    const s = await store.getSession(hash, now());
    if (!s) return null;
    const user = await store.getUser(s.user_id);
    if (!user) return null;
    // Sliding expiry, written at most once a day.
    if (s.expires_at - now() < LIMITS.sessionTtlMs - 24 * 3600 * 1000) {
      await store.extendSession(hash, now() + LIMITS.sessionTtlMs);
    }
    return { user, hash };
  }

  async function stripeWebhook(request, env, store) {
    const secret = env && env.STRIPE_WEBHOOK_SECRET;
    if (!secret) return json(503, { error: "stripe_not_configured" });
    const raw = await request.text();
    if (!raw || raw.length > 200000) return json(400, { error: "bad_payload" });
    const ok = await verifyStripeSignature(
      raw, request.headers.get("stripe-signature") || "", secret, now());
    if (!ok) return json(400, { error: "bad_signature" });
    let event;
    try { event = JSON.parse(raw); } catch (e) { return json(400, { error: "bad_payload" }); }
    const type = event && event.type;
    if (type !== "checkout.session.completed" && type !== "invoice.paid") {
      return json(200, { ok: true, ignored: true });
    }
    const obj = event.data && event.data.object;
    const guide = isGuideEvent(obj);
    if (!guide && !isBookSupportEvent(obj) &&
        !(obj && obj.subscription_details && isBookSupportEvent({ metadata: obj.subscription_details.metadata }))) {
      return json(200, { ok: true, ignored: true });
    }
    if (guide && (type !== "checkout.session.completed" || obj.payment_status !== "paid")) {
      return json(200, { ok: true, ignored: true });
    }
    if (!store || !store.recordSupportPayment) return json(503, { error: "accounts_not_configured" });
    const row = paymentFromStripeEvent(event, now());
    if (guide && row) {
      const c = obj.metadata && obj.metadata.choice;
      row.choice = c === ENOCH_CHOICE || c === DEAD_CHOICE || c === WORSHIP_CHOICE ? c : "guide";
    }
    let fresh = false;
    if (row && row.event_id) fresh = await store.recordSupportPayment(row);
    if (guide && fresh && row.session_id) {
      // The address is used once, to send the link, and is not stored.
      const to = obj.customer_details && obj.customer_details.email;
      const mailer = chooseMailer(env, { local: false });
      if (to && mailer && !mailer.dev) {
        try { await mailer.send(to, guideMessage(row.session_id, row.choice)); } catch (e) { /* the download page still works */ }
      }
    }
    return json(200, { ok: true });
  }

  function paymentAnalytics(row) {
    return { amount_cents: row.amount_cents, currency: row.currency || "",
             created_at: row.created_at, choice: row.choice || "" };
  }

  async function guidePaid(url, store) {
    const id = (url.searchParams.get("session_id") || "").trim();
    if (!/^cs_[A-Za-z0-9_]+$/.test(id) || !store || !store.getSupportPaymentBySession) return false;
    const row = await store.getSupportPaymentBySession(id);
    return row && row.event_id && (row.choice === "guide" || row.choice === ENOCH_CHOICE || row.choice === DEAD_CHOICE || row.choice === WORSHIP_CHOICE) ? row : null;
  }

  async function guideDownload(request, env, url, store) {
    const paid = await guidePaid(url, store);
    if (!paid) return json(404, { error: "not_found" });
    const enoch = paid.choice === ENOCH_CHOICE;
    const dead = paid.choice === DEAD_CHOICE;
    const worship = paid.choice === WORSHIP_CHOICE;
    const asset = worship ? WORSHIP_ASSET_PATH : dead ? DEAD_ASSET_PATH : enoch ? ENOCH_ASSET_PATH : GUIDE_ASSET_PATH;
    if (asset.indexOf("__") === 0 || !env.ASSETS) return json(503, { error: "guide_not_configured" });
    const res = await env.ASSETS.fetch(new Request(new URL(asset, url.origin).toString()));
    if (!res.ok) return json(503, { error: "guide_unavailable" });
    return new Response(res.body, { status: 200, headers: {
      "content-type": "application/pdf",
      "content-disposition": "attachment; filename=\"" + (worship ? WORSHIP_FILENAME : dead ? DEAD_FILENAME : enoch ? ENOCH_FILENAME : GUIDE_FILENAME) + "\"",
      "cache-control": "private, no-store",
      "x-robots-tag": "noindex",
      "x-content-type-options": "nosniff"
    } });
  }

  async function stripeThanks(url, store) {
    const id = (url.searchParams.get("session_id") || "").trim();
    if (!/^cs_[A-Za-z0-9_]+$/.test(id)) return json(200, { verified: false });
    if (!store || !store.getSupportPaymentBySession) return json(200, { verified: false });
    const row = await store.getSupportPaymentBySession(id);
    if (!(row && row.event_id)) return json(200, { verified: false });
    // A guide purchase is counted on its own download page.
    var isGuide = row.choice === "guide" || row.choice === ENOCH_CHOICE || row.choice === DEAD_CHOICE || row.choice === WORSHIP_CHOICE;
    return json(200, isGuide ? { verified: true } : { verified: true, analytics: paymentAnalytics(row) });
  }

  /* POST /api/event {e, s}: one anonymous click, added to a daily total. A
     click is never a sale; Stripe's paid sessions are the sales. */
  async function countEvent(request, store) {
    if (!store) return new Response(null, { status: 204 });
    let body = null;
    try {
      const raw = await request.text();
      if (raw.length <= 300) body = JSON.parse(raw);
    } catch (e) { body = null; }
    const name = body && body.e, src = body && body.s;
    if (!EVENT_NAMES.has(name) || typeof src !== "string" || !/^[a-z0-9-]{1,60}$/.test(src)) {
      return json(400, { error: "bad_event" });
    }
    const ip = request.headers.get("cf-connecting-ip") || "";
    const hour = Math.floor(Date.now() / 3600000);
    if ((await store.hit("ev:" + await sha256("ip:" + ip), hour)) > LIMITS.eventsPerIpPerHour) {
      return new Response(null, { status: 204 });
    }
    try {
      await store.countEvent(new Date(now()).toISOString().slice(0, 10), name, src);
    } catch (e) { /* counting must never get in the way */ }
    return new Response(null, { status: 204 });
  }

  /* GET /api/events?days=7, Authorization: Bearer <WEEKLY_SECRET>.
     Anonymous daily totals: clicks by event and page, plus weekly-email
     signups. No person, address or identifier is in it. */
  async function eventSummary(request, env, url, store) {
    const auth = request.headers.get("authorization") || "";
    if (!env.WEEKLY_SECRET || !sameText(auth, "Bearer " + env.WEEKLY_SECRET)) return json(401, { error: "unauthorized" });
    if (!store || !store.eventTotals) return json(503, { error: "accounts_not_configured" });
    let days = parseInt(url.searchParams.get("days") || "7", 10);
    if (!Number.isFinite(days)) days = 7;
    days = Math.max(1, Math.min(90, days));
    const since = new Date(now() - (days - 1) * 86400000).toISOString().slice(0, 10);
    let rows = [];
    try { rows = await store.eventTotals(since); } catch (e) { return json(503, { error: "events_unavailable" }); }
    const totals = {};
    for (const r of rows) totals[r.name] = (totals[r.name] || 0) + Number(r.n);
    return json(200, { days, since, note: "clicks and signups, not sales; sales are in Stripe", totals, rows });
  }

  async function handle(request, env) {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, "");
    const store = deps.store(env);
    const method = request.method;

    if (path === "/api/health" && method === "GET") {
      const m = chooseMailer(env, { local: isLocal(url) });
      return json(200, { ok: true, accounts: !!store, mail: m ? m.name : null,
                         stripe: !!env.STRIPE_WEBHOOK_SECRET });
    }
    if (path === "/api/event" && method === "POST") return countEvent(request, store);
    if (path === "/api/events" && method === "GET") return eventSummary(request, env, url, store);
    if (path === "/api/stripe/webhook" && method === "POST") {
      return stripeWebhook(request, env, store);
    }
    if (path === "/api/stripe/thanks" && method === "GET") {
      return stripeThanks(url, store);
    }
    if (path === "/api/guide/status" && method === "GET") {
      const paidRow = await guidePaid(url, store);
      return json(200, paidRow ? { paid: true, analytics: paymentAnalytics(paidRow), product: paidRow.choice === ENOCH_CHOICE ? "enoch" : paidRow.choice === DEAD_CHOICE ? "dead" : paidRow.choice === WORSHIP_CHOICE ? "worship" : "map" } : { paid: false });
    }
    if (path === "/api/guide/download" && method === "GET") {
      return guideDownload(request, env, url, store);
    }
    if (!store) return json(503, { error: "accounts_not_configured" });

    // The two routes a browser on this site does not call: the scheduler,
    // which proves itself with WEEKLY_SECRET, and the one-click unsubscribe
    // a mail program posts (RFC 8058), which proves itself with the signed
    // token in the link. Neither carries this site's Origin.
    if (path === "/api/weekly/run" && method === "POST") return weeklyRun(request, env, url, store);
    if (path === "/api/unsubscribe" && url.searchParams.has("t")) return oneClickUnsubscribe(request, env, url, store);

    if (method === "POST") {
      // Same-origin only. A browser always sends Origin on a cross-site POST.
      if (request.headers.get("origin") !== url.origin) return json(403, { error: "bad_origin" });
    } else if (method !== "GET") {
      return json(405, { error: "method" }, { allow: "GET, POST" });
    }

    if (path === "/api/subscribe" && method === "POST") return subscribe(request, url, store, true);
    if (path === "/api/unsubscribe" && method === "POST") return subscribe(request, url, store, false);
    if (path === "/api/auth/request" && method === "POST") return requestLink(request, env, url, store);
    if (path === "/api/auth/verify" && method === "POST") return verify(request, env, url, store);

    const s = await session(request, store);
    if (path === "/api/me" && method === "GET") {
      if (!s) return json(200, { signedIn: false });
      return json(200, { signedIn: true, email: s.user.email, items: await store.countItems(s.user.id) });
    }
    if (!s) return json(401, { error: "signed_out" });

    if (path === "/api/sync" && method === "POST") return sync(request, store, s);
    if (path === "/api/export" && method === "GET") return exportData(store, s);
    if (path === "/api/signout" && method === "POST") {
      await store.delSession(s.hash);
      return json(200, { ok: true }, { "set-cookie": sessionCookie("", url, 0) });
    }
    if (path === "/api/delete" && method === "POST") {
      const r = await readJson(request);
      if (r.error || !r.body || r.body.confirm !== "delete") return json(400, { error: "confirm_required" });
      await store.deleteUser(s.user.id, s.user.email);
      return json(200, { ok: true, deleted: true }, { "set-cookie": sessionCookie("", url, 0) });
    }
    return json(404, { error: "not_found" });
  }

  /* The signup form on the static pages is a plain HTML form -- those pages
     run no script -- so this takes a form post as well as JSON, and answers a
     form with a small page rather than with JSON. It never says whether an
     address was already on the list. */
  async function subscribe(request, url, store, joining) {
    const ct = request.headers.get("content-type") || "";
    const form = /^application\/x-www-form-urlencoded\b/i.test(ct);
    let body = {};
    if (form) {
      const text = await request.text();
      if (text.length > 4096) return json(413, { error: "too_large" });
      body = Object.fromEntries(new URLSearchParams(text));
    } else {
      const r = await readJson(request);
      if (r.error) return json(r.error === "too_large" ? 413 : 400, { error: r.error });
      body = r.body || {};
    }
    const answer = (status, ok, message) => form
      ? noticePage(status, ok, message, ok && !joining ? "Unsubscribed" : undefined)
      : json(status, ok ? { ok: true } : { error: message });
    const email = (typeof body.email === "string" ? body.email : "").trim().toLowerCase();
    if (email.length > 254 || !EMAIL_OK.test(email)) return answer(400, false, "That doesn't look like an email address. Go back and check it.");
    if (body.website) return answer(200, true, "");
    const ip = request.headers.get("cf-connecting-ip") || "unknown";
    const hour = Math.floor(now() / 3600000);
    if ((await store.hit("s:" + await sha256("ip:" + ip), hour)) > LIMITS.perIpPerHour) {
      return answer(429, false, "Too many tries from here just now. Please try again in an hour.");
    }
    const from = typeof body.from === "string" &&
      (body.from === "home" || /^\/[a-z0-9\/-]{0,200}$/.test(body.from)) ? body.from : null;
    if (joining) {
      const t = now();
      const fresh = await store.subscribe(email, t, from);
      // One anonymous daily count per NEW signup, by the page it came from.
      if (fresh && store.countEvent) {
        const src = from === "home" ? "home" : (from ? from.replace(/^\/+|\/+$/g, "").replace(/\//g, "-") : "unknown");
        try {
          await store.countEvent(new Date(t).toISOString().slice(0, 10), "email_signup",
            /^[a-z0-9-]{1,60}$/.test(src) ? src : "other");
        } catch (e) { /* the signup itself is what matters */ }
      }
    }
    else await store.unsubscribe(email);
    return answer(200, true, joining
      ? "Thank you. You're on the list for a new chapter every week."
      : "Done. That address is off the list.");
  }

  async function oneClickUnsubscribe(request, env, url, store) {
    if (request.method !== "GET" && request.method !== "POST") return json(405, { error: "method" }, { allow: "GET, POST" });
    const email = (url.searchParams.get("e") || "").trim().toLowerCase();
    const t = url.searchParams.get("t") || "";
    const good = env.WEEKLY_SECRET && EMAIL_OK.test(email) &&
      sameText(t, await unsubscribeToken(env.WEEKLY_SECRET, email));
    if (!good) {
      return noticePage(400, false, "That unsubscribe link is not valid. Write to us and we will remove your address by hand.", "Not done");
    }
    await store.unsubscribe(email);
    if (request.method === "POST") return json(200, { ok: true });
    return noticePage(200, true, "Done. " + email + " is off the list, and no more weekly chapters will be sent to it.", "Unsubscribed");
  }

  /* POST /api/weekly/run, Authorization: Bearer <WEEKLY_SECRET>.
       {"mode":"dry"}                 who would get what, nothing sent
       {"mode":"test","to":"a@b.c"}   one email, the plan's first chapter, marked [Test];
                                       touches no subscriber
       {"mode":"send"}                the real weekly send (what the cron calls)  */
  async function weeklyRun(request, env, url, store) {
    const auth = request.headers.get("authorization") || "";
    if (!env.WEEKLY_SECRET || !sameText(auth, "Bearer " + env.WEEKLY_SECRET)) return json(401, { error: "unauthorized" });
    const r = await readJson(request);
    if (r.error) return json(400, { error: r.error });
    const body = r.body || {};
    const mode = body.mode;
    if (!["dry", "test", "send"].includes(mode)) return json(400, { error: "mode" });
    if (!env.ASSETS) return json(503, { error: "no_assets" });
    const origin = (env.SITE_ORIGIN || url.origin).replace(/\/+$/, "");
    const res = await env.ASSETS.fetch(new Request(origin + "/data/weekly.json"));
    if (!res.ok) return json(503, { error: "no_weekly_order" });
    const order = (await res.json()).chapters || [];
    if (!order.length) return json(503, { error: "no_weekly_order" });

    const t = now();
    const day = Math.floor(t / 86400000) * 24;
    const month = new Date(t).toISOString().slice(0, 7);
    const cap = Math.min(Number(env.MAIL_DAILY_CAP) || LIMITS.dailyMailCap, WEEKLY.resendPerDay);
    const usedToday = await store.peek("global", day);
    const usedMonth = await store.monthSent(month);
    const room = Math.max(0, Math.min(
      cap - WEEKLY.signInReserve - usedToday,
      WEEKLY.resendPerMonth - WEEKLY.monthHeadroom - usedMonth));
    const build = async (to, pos, test) => {
      const ch = order[pos % order.length];
      const unsub = origin + "/api/unsubscribe?e=" + encodeURIComponent(to) +
        "&t=" + (await unsubscribeToken(env.WEEKLY_SECRET, to));
      return { to, pos, chapter: ch.title, msg: weeklyMessage(ch, origin + ch.url, unsub, { test }) };
    };

    if (mode === "test") {
      const to = (typeof body.to === "string" ? body.to : "").trim().toLowerCase();
      if (!EMAIL_OK.test(to)) return json(400, { error: "bad_email" });
      if (room < 1) return json(429, { error: "daily_cap" });
      if (!env.RESEND_API_KEY) return json(503, { error: "email_not_configured" });
      const one = await build(to, 0, true);
      await resendBatch(env, [one]);
      await store.add("global", day, 1);
      await store.addMonth(month, 1);
      return json(200, { ok: true, mode, sent: 1, chapter: one.chapter, subject: one.msg.subject });
    }

    const ws = weekStart(t);
    const total = await store.weeklyCount();
    const due = await store.weeklyDue(ws, Math.min(room, WEEKLY.batch * 4));
    const msgs = [];
    for (const d of due) msgs.push(await build(d.email, d.pos, false));
    const summary = { ok: true, mode, subscribers: total, weekStart: new Date(ws).toISOString(),
                      room, due: due.length, chapters: order.length };
    if (mode === "dry") {
      // No addresses: the scheduler's log is public. Which chapters, and how many.
      const by = {};
      for (const m of msgs) by[m.chapter] = (by[m.chapter] || 0) + 1;
      summary.preview = by;
      const one = await build("you@example.com", msgs.length ? msgs[0].pos : 0, false);
      summary.sample = { subject: one.msg.subject, text: one.msg.text };
      return json(200, summary);
    }
    if (!env.RESEND_API_KEY) return json(503, { error: "email_not_configured" });
    let sent = 0;
    for (let i = 0; i < msgs.length; i += WEEKLY.batch) {
      const chunk = msgs.slice(i, i + WEEKLY.batch);
      try {
        await resendBatch(env, chunk);
      } catch (e) {
        summary.error = String(e.message || e).slice(0, 300);
        break;
      }
      // Recorded per chunk, so a failure later never re-sends what went.
      await store.weeklyMarkSent(chunk.map(m => ({ email: m.to, pos: (m.pos + 1) % order.length })), now());
      await store.add("global", day, chunk.length);
      await store.addMonth(month, chunk.length);
      sent += chunk.length;
    }
    summary.sent = sent;
    return json(summary.error ? 502 : 200, summary);
  }

  async function requestLink(request, env, url, store) {
    const r = await readJson(request);
    if (r.error) return json(r.error === "too_large" ? 413 : 400, { error: r.error });
    const raw = r.body && typeof r.body.email === "string" ? r.body.email : "";
    const email = raw.trim().toLowerCase();
    if (email.length > 254 || !EMAIL_OK.test(email)) return json(400, { error: "bad_email" });
    // A filled hidden field means a script, not a reader. Answer as if it worked.
    if (r.body && r.body.website) return json(200, { ok: true });

    const mailer = chooseMailer(env, { local: isLocal(url) });
    if (!mailer) return json(503, { error: "email_not_configured" });

    const t = now();
    const hour = Math.floor(t / 3600000), day = Math.floor(t / 86400000) * 24; // buckets are in hours
    const ip = request.headers.get("cf-connecting-ip") || "unknown";
    const eh = await sha256("email:" + email), ih = await sha256("ip:" + ip);
    if ((await store.hit("e:" + eh, hour)) > LIMITS.perEmailPerHour ||
        (await store.hit("i:" + ih, hour)) > LIMITS.perIpPerHour) {
      return json(429, { error: "rate_limited" }, { "retry-after": "3600" });
    }
    const cap = Number(env.MAIL_DAILY_CAP) || LIMITS.dailyMailCap;
    if ((await store.hit("global", day)) > cap) return json(429, { error: "daily_cap" }, { "retry-after": "3600" });

    await store.purge(t);
    const token = randomToken(32);
    await store.putToken(await sha256("login:" + token), email, t, t + LIMITS.tokenTtlMs);
    const origin = (env.SITE_ORIGIN || url.origin).replace(/\/+$/, "");
    const link = origin + "/#/account/verify/" + token;
    if (mailer.dev) return json(200, { ok: true, devLink: link });
    try {
      await mailer.send(email, signInMessage(link));
    } catch (e) {
      return json(502, { error: "mail_failed" });
    }
    return json(200, { ok: true });
  }

  async function verify(request, env, url, store) {
    const r = await readJson(request);
    if (r.error) return json(400, { error: r.error });
    const token = r.body && typeof r.body.token === "string" ? r.body.token : "";
    if (token.length < 20 || token.length > 200) return json(400, { error: "bad_token" });
    const t = now();
    const email = await store.takeToken(await sha256("login:" + token), t);
    if (!email) return json(400, { error: "expired_or_used" });
    const user = await store.upsertUser(email, t, randomToken(16));
    const sid = randomToken(32);
    await store.putSession(await sha256("session:" + sid), user.id, t, t + LIMITS.sessionTtlMs);
    return json(200, { ok: true, email: user.email, items: await store.countItems(user.id) },
      { "set-cookie": sessionCookie(sid, url, Math.floor(LIMITS.sessionTtlMs / 1000)) });
  }

  async function sync(request, store, s) {
    const r = await readJson(request);
    if (r.error) return json(r.error === "too_large" ? 413 : 400, { error: r.error });
    const b = r.body || {};
    const since = Number.isFinite(b.since) ? Math.max(0, b.since - 2000) : 0; // small overlap: idempotent
    const incoming = Array.isArray(b.changes) ? b.changes : [];
    if (incoming.length > LIMITS.changesPerSync) return json(413, { error: "too_many_changes" });
    const t = now();
    const clean = [];
    for (const c of incoming) {
      if (!c || typeof c.k !== "string" || !KEY_OK.test(c.k)) return json(400, { error: "bad_key" });
      const del = c.d ? 1 : 0;
      let v = null;
      if (!del) {
        if (typeof c.v !== "string" || c.v.length > LIMITS.valueBytes) return json(400, { error: "bad_value", key: c.k });
        try { JSON.parse(c.v); } catch (e) { return json(400, { error: "bad_value", key: c.k }); }
        v = c.v;
      }
      const ct = Number.isFinite(c.t) ? Math.max(0, Math.min(Math.floor(c.t), t + LIMITS.skewMs)) : t;
      clean.push({ k: c.k, v, t: ct, d: del });
    }
    if (clean.length) {
      const have = await store.countItems(s.user.id);
      if (have + clean.length > LIMITS.itemsPerUser + LIMITS.changesPerSync) {
        // Cheap guard first; exact check only matters near the ceiling.
        if (have >= LIMITS.itemsPerUser) return json(413, { error: "too_many_items" });
      }
      await store.upsertItems(s.user.id, clean, t);
    }
    const items = await store.itemsSince(s.user.id, since);
    return json(200, { now: t, items });
  }

  async function exportData(store, s) {
    const rows = await store.allItems(s.user.id);
    const out = { format: "thebook-account-export", version: 1, exported: new Date(now()).toISOString(),
                  email: s.user.email, items: rows.map(r => ({ key: r.k, changed: r.t, value: JSON.parse(r.v) })) };
    return new Response(JSON.stringify(out, null, 2), { status: 200, headers: Object.assign({}, JSON_HEADERS, {
      "content-disposition": 'attachment; filename="the-book-account-data.json"' }) });
  }

  return handle;
}

/* The deployed entry point. */
const handler = createHandler({
  store: env => (env.DB ? new D1Store(env.DB) : null)
});

/* /guide/go/map and /guide/go/enoch: the buy buttons for the two $3 PDF
   guides. Each opens a Stripe Checkout Session made here, so that a buyer who
   backs out of checkout lands on /guide/ instead of on stripe.com (a Stripe
   Payment Link cannot set where its back button goes). The session carries the
   same metadata as the Payment Links (project=thebookandme-guide, choice=guide
   or guide-enoch), so the webhook, the download email and /guide/download/
   treat it exactly as before. The Price IDs are the existing live $3 prices;
   they are not secret. Without STRIPE_SECRET_KEY, or if Stripe does not answer,
   the buyer is sent on to the same guide's Payment Link, so buying never breaks.
   Obvious crawlers are sent to /guide/ and never open a session. A plain GET
   never opens a session either: it shows a small page whose button POSTs, so
   link-following scrapers with browser User-Agents open no sessions. Only a
   same-site POST (a pressed buy button) opens one. */
const GUIDE_CHECKOUT = {
  map: {
    price: "price_1Ur7daCJ8WGcNSoKoHk9JDNc",
    choice: "guide",
    link: "https://buy.stripe.com/fZuaEW6jjcusdOGahf5c40C"
  },
  enoch: {
    price: "price_1Ur7dgCJ8WGcNSoKBGyu9KCw",
    choice: ENOCH_CHOICE,
    link: "https://buy.stripe.com/9B68wOePPgKI11Uexv5c40D"
  },
  dead: {
    price: "price_1Ur7mZCJ8WGcNSoKS3mpubAg",
    choice: DEAD_CHOICE,
    link: "https://buy.stripe.com/6oUcN43772TS5iablj5c40E"
  },
  worship: {
    price: "price_1UrA0mCJ8WGcNSoKPIDQL4BH",
    choice: WORSHIP_CHOICE,
    link: "https://buy.stripe.com/00weVcdLLfGEfWO8975c40F"
  }
};
const GUIDE_SITE = "https://thebookandme.com";
const BOT_UA = /bot|crawl|spider|slurp|preview|facebookexternalhit|curl|wget|python|scrapy|httpclient|headless|phantom|lighthouse|monitor|scan|fetch|java\/|go-http|okhttp|libwww|node|axios|feed|validator|archiver/i;

export function isCrawler(request) {
  const ua = request.headers.get("user-agent") || "";
  return !ua.trim() || BOT_UA.test(ua);
}

function guideRef(url) {
  const raw = (url.searchParams.get("ref") || url.searchParams.get("src") ||
    url.searchParams.get("client_reference_id") || "").trim();
  return /^[A-Za-z0-9_-]{1,200}$/.test(raw) ? raw : "";
}

function guideRedirect(to) {
  return new Response(null, { status: 303, headers: {
    location: to,
    "cache-control": "no-store",
    "x-robots-tag": "noindex, nofollow",
    "referrer-policy": "no-referrer"
  } });
}

function guideHtml(body, status) {
  return new Response(body, { status: status || 200, headers: {
    "content-type": "text/html; charset=utf-8",
    "cache-control": "no-store",
    "x-robots-tag": "noindex, nofollow",
    "referrer-policy": "no-referrer",
    "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'"
  } });
}

function guideAttrEsc(s) {
  return String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

const GUIDE_PAGE_STYLE = "<style>body{font:17px/1.5 system-ui,sans-serif;max-width:32rem;margin:3rem auto;padding:0 1rem;color:#222}" +
  "button,.go{display:inline-block;padding:.6rem 1.2rem;border-radius:999px;background:#6b4a2b;color:#fff;border:0;font:inherit;font-weight:600;text-decoration:none;cursor:pointer}</style>";

/* A plain GET (a crawler, a link checker, a pasted address) only shows this
   page. Nothing is asked of Stripe until its button is pressed, which POSTs. */
function guideAskPage(which, ref) {
  const label = which === "enoch" ? "the Enoch Companion" : which === "dead" ? "Where Do the Dead Go?" : which === "worship" ? "They Hated the Worship" : "the Map Guide";
  return guideHtml('<!doctype html><html lang="en"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">' +
    '<title>Continue to checkout — The Book and Me</title>' + GUIDE_PAGE_STYLE + '</head><body>' +
    '<h1>Continue to checkout</h1><p>Press the button to open secure Stripe checkout for ' + label + ' ($' + (which === "worship" ? "2" : "3") + ').</p>' +
    '<form method="post" action="/guide/go/' + which + '">' +
    (ref ? '<input type="hidden" name="ref" value="' + guideAttrEsc(ref) + '">' : '') +
    '<button type="submit">Continue to checkout</button></form>' +
    '<p><a href="/guide/">Back to the guides</a></p></body></html>');
}

/* After the POST made the session, a same-origin page carries the buyer on to
   Stripe. It is a page rather than a redirect to Stripe because the site's
   Content-Security-Policy has form-action 'self', which in Chrome also blocks
   a form POST whose answer redirects to another site. */
function guideOnwardPage(to) {
  const safe = guideAttrEsc(to);
  return guideHtml('<!doctype html><html lang="en"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">' +
    '<meta http-equiv="refresh" content="0;url=' + safe + '">' +
    '<title>Opening checkout — The Book and Me</title>' + GUIDE_PAGE_STYLE + '</head><body>' +
    '<h1>Opening secure checkout…</h1><p>If nothing happens, <a class="go" href="' + safe + '" rel="noreferrer">continue to checkout</a>.</p>' +
    '</body></html>');
}

function sameSitePost(request, url) {
  const origin = request.headers.get("origin");
  if (origin) return origin === url.origin;
  const site = request.headers.get("sec-fetch-site");
  if (site) return site === "same-origin";
  const ref = request.headers.get("referer") || "";
  return ref.startsWith(url.origin + "/");
}

export async function guideCheckout(request, env, url, which, fetcher) {
  if (!Object.prototype.hasOwnProperty.call(GUIDE_CHECKOUT, which)) return guideRedirect(GUIDE_SITE + "/guide/");
  const item = GUIDE_CHECKOUT[which];
  if (request.method !== "GET" && request.method !== "HEAD" && request.method !== "POST") {
    return new Response(null, { status: 405, headers: { allow: "GET, HEAD, POST", "x-robots-tag": "noindex" } });
  }
  if (request.method !== "POST") {
    // GET and HEAD never open a Checkout Session.
    if (request.method === "HEAD" || isCrawler(request)) return guideRedirect(GUIDE_SITE + "/guide/");
    return guideAskPage(which, guideRef(url));
  }
  // Only a form pressed on this site may open a session.
  if (!sameSitePost(request, url)) return guideRedirect(GUIDE_SITE + "/guide/");
  let ref = guideRef(url);
  try {
    const type = request.headers.get("content-type") || "";
    if (type.toLowerCase().indexOf('application/x-www-form-urlencoded') !== -1) {
      const body = new URLSearchParams(await request.text());
      const fromBody = guideRef(new URL("https://x/?" + body.toString()));
      if (fromBody) ref = fromBody;
    }
  } catch (e) { /* keep the query ref */ }
  const fallback = item.link + (ref ? "?client_reference_id=" + encodeURIComponent(ref) : "");
  const key = env && env.STRIPE_SECRET_KEY;
  if (!key) return guideRedirect(fallback);
  const form = new URLSearchParams();
  form.set("mode", "payment");
  form.set("line_items[0][price]", item.price);
  form.set("line_items[0][quantity]", "1");
  form.set("success_url", GUIDE_SITE + "/guide/download/?session_id={CHECKOUT_SESSION_ID}");
  form.set("cancel_url", GUIDE_SITE + "/guide/");
  form.set("metadata[project]", GUIDE_PROJECT);
  form.set("metadata[choice]", item.choice);
  form.set("payment_intent_data[metadata][project]", GUIDE_PROJECT);
  form.set("payment_intent_data[metadata][choice]", item.choice);
  if (ref) form.set("client_reference_id", ref);
  try {
    const res = await (fetcher || fetch)("https://api.stripe.com/v1/checkout/sessions", {
      method: "POST",
      headers: { authorization: "Bearer " + key, "content-type": "application/x-www-form-urlencoded" },
      body: form.toString()
    });
    if (res.ok) {
      const session = await res.json();
      if (session && typeof session.url === "string" && session.url.indexOf("https://checkout.stripe.com/") === 0) {
        return guideOnwardPage(session.url);
      }
    }
  } catch (e) { /* fall through to the Payment Link */ }
  return guideRedirect(fallback);
}


// The daily podcast, started again at Genesis 1 on Heather's approval
// (24 Dec 2026). The static /podcast.xml is the finished first run: every
// chapter in reading order, ending with The Book of the Covenant. This adds
// the second run after it, one episode per day, in that same order, and
// never changes or drops an existing item.
//
// Episode k of the new run (k = 0 is Genesis 1) is dated
// 24 Dec 2026 + k days, 12:00 UTC, the same hour the first run used, and is
// listed once that moment has passed. So each day's episode appears on its
// own with no daily deploy, and nothing is dated in the future. Its GUID is
// new (the chapter address plus "#again-2026-12-24", not a permalink), so
// podcast apps treat it as a new episode. The audio is the same recorded
// Internet Archive file as the first run.
export const PODCAST_RESTART = { start: Date.UTC(2026, 11, 24, 12, 0, 0), tag: "again-2026-12-24" };
const PODCAST_DAY_MS = 86400000;
const RFC822_DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const RFC822_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function podcastDate(ms) {
  const d = new Date(ms);
  const p = (n) => String(n).padStart(2, "0");
  return RFC822_DAYS[d.getUTCDay()] + ", " + p(d.getUTCDate()) + " " + RFC822_MONTHS[d.getUTCMonth()] +
    " " + d.getUTCFullYear() + " " + p(d.getUTCHours()) + ":" + p(d.getUTCMinutes()) + ":" + p(d.getUTCSeconds()) + " +0000";
}

export function podcastRestartCount(nowMs, total) {
  if (!(nowMs >= PODCAST_RESTART.start)) return 0;
  return Math.min(total, Math.floor((nowMs - PODCAST_RESTART.start) / PODCAST_DAY_MS) + 1);
}

export function podcastWithRestart(xml, nowMs) {
  const items = xml.match(/<item>\n[\s\S]*?<\/item>\n/g) || [];
  const n = podcastRestartCount(nowMs, items.length);
  const close = xml.lastIndexOf("</channel>");
  if (!n || close < 0) return xml;
  const added = [];
  for (let k = 0; k < n; k++) {
    let it = items[k];
    const g = /<guid isPermaLink="true">([^<]*)<\/guid>/.exec(it);
    if (!g) return xml;
    it = it.replace(g[0], "<guid isPermaLink=\"false\">" + g[1] + "#" + PODCAST_RESTART.tag + "</guid>");
    it = it.replace(/<pubDate>[^<]*<\/pubDate>/, "<pubDate>" + podcastDate(PODCAST_RESTART.start + k * PODCAST_DAY_MS) + "</pubDate>");
    it = it.replace(/<itunes:episode>\d+<\/itunes:episode>/, "<itunes:episode>" + (items.length + k + 1) + "</itunes:episode>");
    added.push(it);
  }
  let head = xml.slice(0, close);
  const tail = xml.slice(close);
  head = head.replace(/<lastBuildDate>[^<]*<\/lastBuildDate>/,
    "<lastBuildDate>" + podcastDate(PODCAST_RESTART.start + (n - 1) * PODCAST_DAY_MS) + "</lastBuildDate>");
  return head + added.join("") + tail;
}

async function podcastFeed(request, env) {
  if (request.method !== "GET" && request.method !== "HEAD") return env.ASSETS.fetch(request);
  // Always read the stored file with GET, so a HEAD request still sees the feed.
  const asset = await env.ASSETS.fetch(new Request(request.url, { method: "GET" }));
  if (asset.status !== 200) return asset;
  try {
    const xml = await asset.text();
    const out = podcastWithRestart(xml, Date.now());
    const headers = new Headers(asset.headers);
    headers.delete("etag");
    headers.delete("content-length");
    headers.delete("last-modified");
    if (out === xml) return new Response(request.method === "HEAD" ? null : xml, { status: 200, headers });
    headers.set("content-type", "application/xml");
    return new Response(request.method === "HEAD" ? null : out, { status: 200, headers });
  } catch (e) {
    return env.ASSETS.fetch(request);
  }
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const go = /^\/guide\/go(?:\/([a-z]*))?\/?$/.exec(url.pathname);
    if (go) {
      try {
        return await guideCheckout(request, env || {}, url, go[1] || "");
      } catch (e) {
        return guideRedirect(GUIDE_SITE + "/guide/");
      }
    }
    if (url.pathname === "/podcast.xml") {
      try {
        return await podcastFeed(request, env);
      } catch (e) {
        return env.ASSETS.fetch(request);
      }
    }
    if (url.pathname === "/api" || url.pathname.startsWith("/api/")) {
      try {
        return await handler(request, env);
      } catch (e) {
        return json(500, { error: "server_error" });
      }
    }
    return env.ASSETS.fetch(request);
  }
};
