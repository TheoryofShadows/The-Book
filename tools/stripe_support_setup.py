#!/usr/bin/env python3
"""Create the Stripe objects behind /support/ and write their Payment Links
into tools/support_links.json.

    STRIPE_SECRET_KEY=sk_test_... python3 tools/stripe_support_setup.py
    STRIPE_SECRET_KEY=sk_live_... python3 tools/stripe_support_setup.py --live

The key is read from the environment only, never from a file in the repo,
and is never printed. Without --live a live key is refused, so a test run
cannot create anything that can take real money.

Idempotent: every price carries a lookup_key, and an existing price with
that key (and its existing support Payment Link) is reused rather than made
again. Only objects tagged metadata[project]=thebookandme-support are ever
touched, so the other products on the same Stripe account are left alone.

What it makes (amounts in USD):
  monthly  $3  Friend of The Book and Me
  monthly  $5  Supporter
  monthly  $10 Founding Supporter
  one-time, customer chooses the amount, suggested $5 / $10 / $25
           (three links, each opening with its suggestion filled in)
Each link sends the payer to /support/thanks/?session_id={CHECKOUT_SESSION_ID} when
the checkout completes. Standard library only.
"""

import base64
import json
import os
import sys
import urllib.parse
import urllib.request

API = "https://api.stripe.com/v1/"
TAG = "thebookandme-support"
THANKS = "https://thebookandme.com/support/thanks/?session_id={CHECKOUT_SESSION_ID}"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "support_links.json")

PLAN = [
    # key, product name, amount (cents), recurring?
    ("friend", "Friend of The Book and Me (monthly support)", 300, True),
    ("supporter", "Supporter of The Book and Me (monthly support)", 500, True),
    ("founding", "Founding Supporter of The Book and Me (monthly support)", 1000, True),
    ("once-5", "One-time contribution to The Book and Me", 500, False),
    ("once-10", "One-time contribution to The Book and Me", 1000, False),
    ("once-25", "One-time contribution to The Book and Me", 2500, False),
]
DESCRIPTION = ("Supports the ongoing operation and development of The Book and "
               "Me (thebookandme.com). Not tax-deductible.")


def _flat(prefix, value, out):
    if isinstance(value, dict):
        for k, v in value.items():
            _flat("%s[%s]" % (prefix, k) if prefix else k, v, out)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _flat("%s[%d]" % (prefix, i), v, out)
    elif isinstance(value, bool):
        out.append((prefix, "true" if value else "false"))
    else:
        out.append((prefix, str(value)))
    return out


def call(key, method, path, params=None):
    data = urllib.parse.urlencode(_flat("", params or {}, []))
    url = API + path
    body = None
    if method == "GET":
        url += ("?" + data) if data else ""
    else:
        body = data.encode()
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("Authorization", "Basic " + base64.b64encode((key + ":").encode()).decode())
    req.add_header("Stripe-Version", "2024-06-20")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as err:
        msg = json.load(err).get("error", {}).get("message", "")
        raise SystemExit("Stripe %s %s failed: %s" % (method, path, msg))


def main(argv):
    live = "--live" in argv
    key = os.environ.get("STRIPE_SECRET_KEY", "")
    if not key.startswith(("sk_test_", "rk_test_", "sk_live_", "rk_live_")):
        raise SystemExit("Set STRIPE_SECRET_KEY in the environment (a test key unless --live).")
    is_live_key = "_live_" in key
    if is_live_key and not live:
        raise SystemExit("Refusing a live key without --live. Use a test key first.")
    if live and not is_live_key:
        raise SystemExit("--live given but the key is a test key.")

    links = {}
    made = {}  # the three one-time prices share one product
    for slug, name, cents, recurring in PLAN:
        lookup = "tbm_support_%s" % slug.replace("-", "_")
        found = call(key, "GET", "prices", {"lookup_keys": [lookup], "limit": 1})["data"]
        if found:
            price = found[0]
        else:
            if name not in made:
                made[name] = call(key, "POST", "products", {
                    "name": name, "description": DESCRIPTION,
                    "metadata": {"project": TAG}})["id"]
            p = {"product": made[name], "currency": "usd",
                 "lookup_key": lookup, "metadata": {"project": TAG}}
            if recurring:
                p["unit_amount"] = cents
                p["recurring"] = {"interval": "month"}
                p["nickname"] = name
            else:
                p["custom_unit_amount"] = {"enabled": True, "preset": cents,
                                           "minimum": 100, "maximum": 100000}
                p["nickname"] = "One-time, suggested $%d" % (cents // 100)
            price = call(key, "POST", "prices", p)
        existing = [pl for pl in call(key, "GET", "payment_links",
                                      {"active": True, "limit": 100})["data"]
                    if (pl.get("metadata") or {}).get("tbm_price") == price["id"]]
        if existing:
            link = existing[0]
        else:
            link = call(key, "POST", "payment_links", {
                "line_items": [{"price": price["id"], "quantity": 1}],
                "after_completion": {"type": "redirect",
                                     "redirect": {"url": THANKS}},
                "metadata": {"project": TAG, "tbm_price": price["id"],
                             "choice": slug},
            })
        links[slug] = link["url"]
        print("%-10s %s" % (slug, link["url"]))

    with open(OUT, encoding="utf-8") as fh:
        conf = json.load(fh)
    conf["mode"] = "live" if live else "test"
    conf["links"] = links
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(conf, fh, indent=2)
        fh.write("\n")
    print("wrote", os.path.relpath(OUT), "(mode: %s)" % conf["mode"])


if __name__ == "__main__":
    main(sys.argv[1:])
