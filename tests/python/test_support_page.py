#!/usr/bin/env python3
"""The support page takes no payment itself and says nothing untrue.

Every button leads to a Stripe Payment Link through a /support/go/<choice>/
hop; the page carries no key, collects no card detail, and with no links
configured it says plainly that nothing is open yet.
"""

import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir, os.pardir, "tools"))
import build_pages                                              # noqa: E402

KEYS = [k for k, _, _, _ in build_pages.SUPPORT_CHOICES]
MESSAGE = ("The Book and Me exists to make biblical and historical writings "
           "accessible to everyone. Your support helps maintain the website, "
           "preserve its growing library, and make these texts available to "
           "future readers.")


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


def flat(s):
    return " ".join(re.sub(r"<[^>]+>", " ", s).split())


class Closed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp()
        build_pages.support_pages(cls.out, {k: None for k in KEYS})
        cls.page = read(cls.out, "support", "index.html")

    def test_heading_and_message(self):
        self.assertIn("<h1>SUPPORT THE BOOK AND ME</h1>", self.page)
        self.assertIn(MESSAGE, flat(self.page))

    def test_says_not_open_and_is_not_indexed(self):
        self.assertIn("Not open yet", self.page)
        self.assertIn('content="noindex"', self.page)
        self.assertFalse(os.path.exists(os.path.join(self.out, "support", "go")))
        self.assertNotIn("buy.stripe.com", self.page)

    def test_thanks_page_is_never_indexed(self):
        thanks = read(self.out, "support", "thanks", "index.html")
        self.assertIn('content="noindex"', thanks)
        self.assertIn("assets/support-thanks.js", thanks)
        self.assertIn('id="payment-status"', thanks)


class Open(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp()
        cls.links = {k: "https://buy.stripe.com/test_%s" % k.replace("-", "") for k in KEYS}
        build_pages.support_pages(cls.out, cls.links)
        cls.page = read(cls.out, "support", "index.html")

    def test_every_choice_goes_through_its_own_hop(self):
        for k in KEYS:
            self.assertIn('href="go/%s/"' % k, self.page)
            hop = read(self.out, "support", "go", k, "index.html")
            self.assertIn('id="go" href="%s"' % self.links[k], hop)
            self.assertIn('content="noindex"', hop)
            self.assertIn("assets/support-go.js", hop)

    def test_open_page_is_indexable_and_honest(self):
        self.assertNotIn('content="noindex"', self.page)
        self.assertNotIn("Not open yet", self.page)
        text = flat(self.page).lower()
        for must in ("not tax-deductible", "at any time",
                     "stripe", "never sees or stores your card"):
            self.assertIn(must, text)

    def test_manage_link_points_at_the_stripe_portal(self):
        self.assertTrue(build_pages.SUPPORT_MANAGE_URL.startswith("https://billing.stripe.com/p/login/"))
        self.assertGreaterEqual(self.page.count(build_pages.SUPPORT_MANAGE_URL), 2)
        self.assertIn("Manage or cancel your monthly support", flat(self.page))
        self.assertIn(build_pages.SUPPORT_MANAGE_URL,
                      read(self.out, "support", "thanks", "index.html"))

    def test_tiers_and_amounts(self):
        text = flat(self.page)
        for name, amt in (("Friend of The Book and Me", 3), ("Supporter", 5),
                          ("Founding Supporter", 10)):
            self.assertIn("%s $%d a month" % (name, amt), text)
        for amt in (5, 10, 25):
            self.assertIn(">$%d<" % amt, self.page)

    def test_no_secret_anywhere(self):
        for root, _, files in os.walk(os.path.join(self.out, "support")):
            for f in files:
                self.assertNotRegex(read(root, f), r"\b[sr]k_(live|test)_|whsec_")


class Config(unittest.TestCase):
    def test_only_stripe_links_are_accepted(self):
        path = os.path.join(tempfile.mkdtemp(), "links.json")
        with open(path, "w") as fh:
            fh.write('{"links": {"friend": "https://evil.example/pay"}}')
        with self.assertRaises(SystemExit):
            build_pages.support_links(path)

    def test_committed_config_parses(self):
        links = build_pages.support_links()
        self.assertEqual(sorted(links), sorted(KEYS))

    def test_frontend_never_holds_a_key(self):
        root = os.path.join(HERE, os.pardir, os.pardir)
        for rel in ("tools/support_links.json", "docs/assets/support-go.js",
                    "docs/index.html"):
            self.assertNotRegex(read(root, rel), r"\b[sr]k_(live|test)_[A-Za-z0-9]|whsec_[A-Za-z0-9]")


LINE = "The Book and Me is free for everyone, forever. If it helps you, you can keep it going:"


class Visible(unittest.TestCase):
    """Support is easy to find, and says only what is already true."""

    def test_each_tier_says_what_it_helps_pay_for(self):
        out = tempfile.mkdtemp()
        build_pages.support_pages(out, {k: "https://buy.stripe.com/test_%s" % k.replace("-", "") for k in KEYS})
        page = read(out, "support", "index.html")
        self.assertEqual(page.count('tier-helps"'), 4)
        text = flat(page)
        self.assertEqual(text.count("Helps pay for the web hosting and the domain"), 3)
        self.assertIn("A one-time contribution helps pay for the web hosting", text)

    def test_footer_and_chapter_pages_carry_the_line(self):
        root = os.path.join(HERE, os.pardir, os.pardir)
        self.assertIn(LINE, flat(read(root, "docs", "index.html")))
        footer = build_pages.footer(3)
        self.assertIn(LINE, flat(footer))
        self.assertIn('href="../../../support/">ways to support</a>', footer)


if __name__ == "__main__":
    unittest.main()
