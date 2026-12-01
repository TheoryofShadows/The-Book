-- Verified reader-support payments for thebookandme.com, written only after
-- the Stripe webhook signature has been checked. The worker also runs these
-- statements with IF NOT EXISTS before its first write.
--
-- What is stored, and nothing else:
--   event_id      Stripe event id (idempotency key)
--   created_at    when we accepted the event (ms since 1970)
--   type          checkout.session.completed or invoice.paid
--   session_id    Checkout Session id (cs_...), when present
--   invoice_id    Invoice id, when present
--   amount_cents  amount in the smallest currency unit
--   currency      lowercase currency code
--   livemode      1 if live, 0 if test
--   choice        friend / supporter / founding / once-5 / once-10 / once-25
--   mode          payment or subscription
--
-- No email, name, or card detail is stored.

CREATE TABLE IF NOT EXISTS support_payments (
  event_id     TEXT PRIMARY KEY,
  created_at   INTEGER NOT NULL,
  type         TEXT NOT NULL,
  session_id   TEXT,
  invoice_id   TEXT,
  amount_cents INTEGER,
  currency     TEXT,
  livemode     INTEGER NOT NULL,
  choice       TEXT,
  mode         TEXT
);
CREATE INDEX IF NOT EXISTS support_payments_session ON support_payments(session_id);
