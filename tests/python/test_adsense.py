"""Google AdSense site verification: ads.txt, the head tag on every page, and a policy that lets it load.

ads.txt is a committed file at the site root. The tag is written by the page
builders (tools/build_pages.py, tools/build_embed.py) and by hand only on the two
committed pages, docs/index.html and docs/stories/index.html. The security policy
is sent both as a header (tools/deploy_cloudflare.py) and as a <meta> in the pages,
and both are enforced, so both must allow the AdSense hosts.
"""
import glob
import os
import re
import sys
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import deploy_cloudflare  # noqa: E402

DOCS = os.path.join(ROOT, "docs")
ADS_TXT = "google.com, pub-4554950234745543, DIRECT, f08c47fec0942fa0"
TAG = ('<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
       '?client=ca-pub-4554950234745543" crossorigin="anonymous"></script>')
HOSTS = ("https://pagead2.googlesyndication.com", "https://googleads.g.doubleclick.net",
         "https://tpc.googlesyndication.com", "https://adservice.google.com", "https://www.google.com",
         "https://fundingchoicesmessages.google.com", "https://*.adtrafficquality.google")
FRAMES = ("https://googleads.g.doubleclick.net", "https://tpc.googlesyndication.com")


def directives(policy):
    out = {}
    for part in policy.split(";"):
        bits = part.split()
        if bits:
            out[bits[0]] = set(bits[1:])
    return out


def allows_adsense(policy):
    d = directives(policy)
    for name in ("script-src", "img-src", "connect-src"):
        if not set(HOSTS) <= d.get(name, set()):
            return False
    frames = d.get("frame-src", d.get("child-src", d.get("default-src", set())))
    return set(FRAMES) <= frames


class AdSense(unittest.TestCase):
    def test_ads_txt_is_exact(self):
        with open(os.path.join(DOCS, "ads.txt"), encoding="utf-8") as fh:
            self.assertEqual(fh.read().strip(), ADS_TXT)

    def test_ads_txt_is_served_as_plain_text(self):
        self.assertIn("/ads.txt\n  Content-Type: text/plain", deploy_cloudflare.HEADERS)

    def test_the_committed_pages_carry_the_tag_in_the_head(self):
        for rel in ("index.html", os.path.join("stories", "index.html")):
            with open(os.path.join(DOCS, rel), encoding="utf-8") as fh:
                head = fh.read().split("</head>")[0]
            self.assertIn(TAG, head, rel)

    def test_every_built_page_carries_the_tag_in_the_head(self):
        pages = glob.glob(os.path.join(DOCS, "**", "*.html"), recursive=True)
        built = [p for p in pages if os.path.basename(p) != "the-book.html"]
        if len(built) < 3:
            self.skipTest("pages not built; run tools/build_pages.py docs")
        missing = []
        for p in built:
            with open(p, encoding="utf-8") as fh:
                if TAG not in fh.read().split("</head>")[0]:
                    missing.append(os.path.relpath(p, DOCS))
        self.assertEqual(missing, [], "%d pages lack the AdSense tag" % len(missing))

    def test_the_header_policies_allow_adsense(self):
        self.assertTrue(allows_adsense(deploy_cloudflare.CSP))
        self.assertTrue(allows_adsense(deploy_cloudflare.EMBED_CSP))

    def test_the_page_policies_allow_adsense(self):
        pages = [os.path.join(DOCS, "index.html")] + glob.glob(
            os.path.join(DOCS, "**", "*.html"), recursive=True)
        checked = 0
        for p in pages:
            if os.path.basename(p) == "the-book.html":
                continue
            with open(p, encoding="utf-8") as fh:
                m = re.search(r'http-equiv="Content-Security-Policy" content="([^"]*)"', fh.read())
            if m:
                checked += 1
                self.assertTrue(allows_adsense(m.group(1)), os.path.relpath(p, DOCS))
        self.assertGreater(checked, 0)

    def test_the_policy_stays_strict_otherwise(self):
        for policy in (deploy_cloudflare.CSP, deploy_cloudflare.EMBED_CSP):
            d = directives(policy)
            self.assertEqual(d["default-src"], {"'self'"})
            self.assertEqual(d["object-src"], {"'none'"})
            self.assertNotIn("*", d["script-src"])
            self.assertNotIn("'unsafe-inline'", d["script-src"])
            self.assertNotIn("https:", d["script-src"])


if __name__ == "__main__":
    unittest.main()
