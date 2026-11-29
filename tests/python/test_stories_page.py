#!/usr/bin/env python3
"""The Stories page, as a crawler sees it.

The interactive shelf is a script. Its first HTML used to say only
"Loading the stories…", with no chapter links, and its own links are
hash routes a crawler cannot request. The page now ships a static list
of every story pointing at the public /read/… addresses, and the script
still replaces that list once it runs.
"""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                os.pardir, os.pardir, "tools"))

import build_pages                                            # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    os.pardir, os.pardir)
PAGE = os.path.join(ROOT, "docs", "stories", "index.html")
DATA = os.path.join(ROOT, "docs", "data")


class TheStoriesPage(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.path.exists(PAGE):
            raise unittest.SkipTest("no stories page built yet")
        with open(PAGE, encoding="utf-8") as fh:
            cls.html = fh.read()
        import json
        with open(os.path.join(DATA, "stories.json"), encoding="utf-8") as fh:
            cls.catalog = json.load(fh)

    def test_the_script_is_still_there(self):
        """The interactive shelf, search, and listen must keep working."""
        self.assertIn("<script>", self.html)
        self.assertIn("load().catch", self.html)
        self.assertIn("/data/stories.json", self.html)

    def test_the_loading_placeholder_is_gone(self):
        """A crawler that does not run the script must not be left with
        only a 'Loading…' line and no way into the chapters."""
        self.assertNotIn("Loading the stories", self.html)
        self.assertIn("<!-- stories-static -->", self.html)
        self.assertIn('id="app"', self.html)

    def test_every_story_has_a_public_chapter_link(self):
        stories = self.catalog["stories"]
        m = re.search(r'<!-- stories-static -->.*<!-- /stories-static -->',
                      self.html, re.S)
        self.assertTrue(m, "no stories-static block")
        app = m.group(0)
        self.assertNotIn('id="q"', app,
                         "static list must not include the script's search box, "
                         "or the script will not replace it")
        links = re.findall(r'href="(https://thebookandme.com/read/[^"]+/)"', app)
        self.assertEqual(len(links), len(stories),
                         "expected one public chapter link per story, got %d of %d"
                         % (len(links), len(stories)))
        self.assertIn("https://thebookandme.com/read/genesis/1/", links)

    def test_the_fallback_builder_agrees_with_the_page(self):
        """A rebuild must not drift from what is committed."""
        built = build_pages.stories_fallback_html(DATA)
        self.assertIn(built, self.html)


if __name__ == "__main__":
    unittest.main()
