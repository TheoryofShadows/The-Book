"""The response headers the deploy sends, and whether they agree with the policy in the pages.

tools/deploy_cloudflare.py writes the _headers file. The home page carries a
Content-Security-Policy <meta>; the header must allow at least everything that one allows
(both are enforced together, so a header narrower than the page would break the page), and it
adds frame-ancestors, which a <meta> cannot carry.
"""
import os
import re
import sys
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import deploy_cloudflare  # noqa: E402


def directives(policy):
    out = {}
    for part in policy.split(";"):
        bits = part.split()
        if bits:
            out[bits[0]] = set(bits[1:])
    return out


class TheHeaders(unittest.TestCase):
    def setUp(self):
        self.h = deploy_cloudflare.HEADERS

    def test_hsts_is_six_months_without_subdomains_or_preload(self):
        m = re.search(r"Strict-Transport-Security: (.+)", self.h)
        self.assertTrue(m)
        self.assertEqual(m.group(1).strip(), "max-age=15552000")

    def test_framing_is_refused_twice(self):
        self.assertIn("X-Frame-Options: DENY", self.h)
        self.assertIn("frame-ancestors 'none'", self.h)

    def test_permissions_policy_present(self):
        self.assertRegex(self.h, r"Permissions-Policy: .*camera=\(\)")

    def test_header_policy_covers_the_pages_policies(self):
        header = directives(deploy_cloudflare.CSP)
        for rel in ("docs/index.html",):
            with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
                html = fh.read()
            meta = re.search(r'http-equiv="Content-Security-Policy" content="([^"]*)"', html)
            self.assertTrue(meta, rel)
            for name, vals in directives(meta.group(1)).items():
                self.assertIn(name, header, "%s: header lacks %s" % (rel, name))
                self.assertTrue(vals <= header[name],
                                "%s: header narrower than page for %s: %r"
                                % (rel, name, sorted(vals - header[name])))

    def test_the_offline_copy_is_not_given_the_policy(self):
        """It has an inline script, so the header policy would blank it."""
        for path in ("/the-book", "/the-book.html"):
            self.assertIn(path + "\n  ! Content-Security-Policy", self.h)

    def test_the_offline_copy_is_not_for_search(self):
        """Pages serves the file at /the-book; that URL must say noindex."""
        for path in ("/the-book", "/the-book.html"):
            block = self.h.split(path, 1)[1].split("\n/")[0]
            self.assertIn("X-Robots-Tag: noindex", block, path)


    def test_images_are_cached_for_a_week_and_the_code_is_not(self):
        """Images and icons rarely change and are not fingerprinted, so a week with
        a day of stale-while-revalidate. The scripts and stylesheet keep the
        platform default, because they change with the data they read."""
        for path in ("/assets/*.png", "/assets/*.jpg", "/assets/*.svg", "/favicon.ico"):
            block = self.h.split("\n" + path + "\n", 1)[1].split("\n/")[0]
            self.assertIn("Cache-Control: public, max-age=604800", block, path)
        for path in ("/assets/*.js", "/assets/*.css", "/assets/*"):
            self.assertNotIn("\n" + path + "\n", self.h, path)


if __name__ == "__main__":
    unittest.main()
