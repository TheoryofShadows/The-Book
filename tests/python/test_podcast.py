"""The podcast feed lists only recordings we actually host, book by book, each book in chapter order."""
import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET

import _tools  # noqa: F401
import audio_catalog
import build_podcast


ROOT = _tools.ROOT
DATA = os.path.join(ROOT, "docs", "data")
ITUNES = "http://www.itunes.com/dtds/podcast-1.0.dtd"
ATOM = "http://www.w3.org/2005/Atom"


class TheCatalog(unittest.TestCase):
    def setUp(self):
        self.catalog = audio_catalog.load()

    def test_every_entry_is_a_work_and_chapter_index_in_the_library(self):
        chapters = self.catalog["chapters"]
        self.assertGreaterEqual(len(chapters), 1000)
        works = {
            name[:-5]
            for name in os.listdir(os.path.join(DATA, "works"))
            if name.endswith(".json")
        }
        stray = []
        for key, size in chapters.items():
            if "/" not in key:
                stray.append(key)
                continue
            wid, _, rest = key.partition("/")
            if wid not in works or not rest.isdigit() or int(size) <= 0:
                stray.append(key)
        self.assertEqual(stray, [])

    def test_a_known_chapter_is_present_and_a_missing_one_is_not(self):
        self.assertTrue(audio_catalog.has("genesis", 0))
        self.assertTrue(audio_catalog.m4a_url("genesis", 0).endswith("genesis/0.m4a"))
        # The Sinodos was still unrecorded when this catalog was written.
        # If it has since been uploaded, refreshing the catalog is fine;
        # the assertion is only that has() agrees with the file.
        self.assertEqual(audio_catalog.has("the-sinodos", 0),
                         "the-sinodos/0" in self.catalog["chapters"])


class TheFeed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        os.symlink(DATA, os.path.join(cls.tmp.name, "data"))
        cls.path, cls.n, cls.nbytes = build_podcast.write(cls.tmp.name)
        cls.tree = ET.parse(cls.path)
        cls.ns = {"itunes": ITUNES, "atom": ATOM}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_it_is_rss_with_itunes_tags_and_this_shows_name(self):
        root = self.tree.getroot()
        self.assertEqual(root.tag, "rss")
        channel = root.find("channel")
        self.assertEqual(channel.findtext("title"), "The Book and Me")
        self.assertEqual(channel.findtext("{%s}author" % ITUNES), "The Book and Me")
        self.assertIsNotNone(channel.find("{%s}image" % ITUNES))
        self.assertIn("podcast-cover.jpg", channel.find("{%s}image" % ITUNES).get("href"))
        self.assertTrue(channel.findtext("{%s}explicit" % ITUNES) in ("false", "no"))
        self_link = channel.find("{%s}link" % ATOM)
        self.assertEqual(self_link.get("href"), "https://thebookandme.com/podcast.xml")
        with open(self.path, encoding="utf-8") as fh:
            head = fh.read(300)
        self.assertIn('<?xml-stylesheet type="text/xsl" href="/podcast.xsl"?>', head)

    def test_every_enclosure_is_a_published_m4a(self):
        catalog = audio_catalog.load()["chapters"]
        items = self.tree.findall("channel/item")
        self.assertEqual(len(items), self.n)
        self.assertGreater(self.n, 100)
        self.assertLessEqual(self.n, build_podcast.MAX_ITEMS)
        seen = []
        for item in items:
            enc = item.find("enclosure")
            url = enc.get("url")
            self.assertTrue(url.endswith(".m4a"), url)
            self.assertEqual(enc.get("type"), "audio/mp4")
            # .../download/the-book-read-aloud/<work>/<index>.m4a
            rel = url.split("/the-book-read-aloud/", 1)[1][:-4]
            self.assertIn(rel, catalog)
            self.assertEqual(int(enc.get("length")), catalog[rel])
            seen.append(rel)
        self.assertEqual(len(seen), len(set(seen)))

    def test_episodes_run_in_story_order_and_the_feed_stays_a_sensible_size(self):
        # itunes:episode 1 is the first published chapter in story order,
        # regardless of where it sits in the file (newest-first).
        items = self.tree.findall("channel/item")
        by_ep = {int(i.findtext("{%s}episode" % ITUNES)): i for i in items}
        first = by_ep[1]
        last = by_ep[max(by_ep)]
        self.assertIn("Genesis 1", first.findtext("title"))
        self.assertTrue(first.find("enclosure").get("url").endswith("genesis/0.m4a"))
        # The file itself is ascending: Genesis 1 first, the last episode last.
        self.assertEqual(items[0].findtext("{%s}episode" % ITUNES), "1")
        self.assertEqual(items[-1].findtext("{%s}episode" % ITUNES),
                         str(max(by_ep)))
        self.assertEqual(
            [int(i.findtext("{%s}episode" % ITUNES)) for i in items],
            list(range(1, len(items) + 1)))
        self.assertEqual(
            self.tree.find("channel").findtext("{%s}type" % ITUNES), "serial")
        seasons = [int(i.findtext("{%s}season" % ITUNES)) for i in items]
        self.assertEqual(seasons[0], 1)
        self.assertEqual(sorted(set(seasons)), list(range(1, max(seasons) + 1)))
        # The full library is about 2 MB. A few megabytes is the point where
        # podcast apps start dropping a feed.
        self.assertLess(self.nbytes, 3_000_000, self.nbytes)
        # pubDate of episode 1 is earlier than the last.
        import email.utils
        first_date = email.utils.parsedate_to_datetime(first.findtext("pubDate"))
        last_date = email.utils.parsedate_to_datetime(last.findtext("pubDate"))
        self.assertLess(first_date, last_date)

    def test_guid_is_the_chapter_page(self):
        item = self.tree.find("channel/item")
        guid = item.find("guid")
        self.assertTrue(guid.text.startswith("https://thebookandme.com/read/"))
        self.assertEqual(guid.get("isPermaLink"), "true")


    def test_books_are_together_and_each_book_runs_in_chapter_order(self):
        import build_podcast
        items = self.tree.findall("channel/item")
        books, seasons = [], []
        for item in items:
            wid = item.find("guid").text.split("/read/")[1].split("/")[0]
            books.append(build_podcast.book_of(wid))
            seasons.append(int(item.findtext("{%s}season" % ITUNES)))
        runs = [b for k, b in enumerate(books) if k == 0 or books[k - 1] != b]
        # No book comes back after another book has started.
        self.assertEqual(len(runs), len(set(runs)))
        # One season per book, contiguous, numbered in book order.
        self.assertEqual(len(set(seasons)), len(runs))
        for k in range(1, len(items)):
            same = books[k] == books[k - 1]
            self.assertEqual(seasons[k] == seasons[k - 1], same)
        # 1 Enoch is one book, chapters 1 to 108 in order.
        enoch = [i.findtext("title") for i, b in zip(items, books) if b == "1-enoch"]
        self.assertEqual(enoch, ["1 Enoch Chapter %d" % n for n in range(1, 109)])
        # Genesis is whole and in order, 1 to 50.
        gen = [i.findtext("title") for i in items
               if "/read/genesis/" in i.find("guid").text]
        self.assertEqual(gen, ["Genesis %d" % n for n in range(1, 51)])
        # Numbers sort as numbers: Vision 3 goes 1, 2, ... 9, 10, not 1, 10.
        v3 = [i.findtext("title") for i in items
              if "/read/vision-3/" in i.find("guid").text]
        self.assertEqual(v3, sorted(v3, key=lambda t: int(t.rsplit(" ", 1)[1])))

    def test_podcast_list_book_names_not_truncated(self):
        import shutil, subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("node not available")
        js = open(os.path.join(ROOT, "docs", "assets", "podcast-list.js"), encoding="utf-8").read()
        script = (
            "const src = " + json.dumps(js) + ";\n"
            + r"const m = src.match(/function bookName\(title\) \{[\s\S]*?\n  \}/);" + "\n"
            + "if (!m) throw new Error('bookName not found');\n"
            + "const fn = new Function(m[0] + '; return bookName;')();\n"
            + "const cases = ["
            + "  ['1 Chronicles 1', '1 Chronicles'],"
            + "  ['1 Corinthians 16', '1 Corinthians'],"
            + "  ['2 Chronicles 36', '2 Chronicles'],"
            + "  ['2 Corinthians 13', '2 Corinthians'],"
            + "  ['Genesis 12', 'Genesis'],"
            + "  ['1 Enoch Chapter 4', '1 Enoch']"
            + "];\n"
            + "for (const [inp, exp] of cases) {"
            + "  const got = fn(inp);"
            + "  if (got !== exp) throw new Error(inp + ' -> ' + got + ' != ' + exp);"
            + "}"
        )
        res = subprocess.run([node, "-e", script], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)


    def test_enclosures_go_through_op3_and_guids_are_unchanged(self):
        # OP3 counts podcast-app downloads, then redirects to archive.org.
        # The prefix must be OP3's documented form (no second "https://"),
        # and the <guid> must stay the chapter page so apps never duplicate
        # an episode.
        for item in self.tree.findall("channel/item"):
            url = item.find("enclosure").get("url")
            self.assertTrue(url.startswith(
                "https://op3.dev/e/archive.org/download/the-book-read-aloud/"), url)
            self.assertNotIn("op3.dev/e/http", url)
            self.assertEqual(item.findtext("guid"), item.findtext("link"))
            self.assertTrue(item.findtext("guid").startswith(
                "https://thebookandme.com/read/"))
        self.assertEqual(build_podcast.op3_url("https://a.example/x.m4a"),
                         "https://op3.dev/e/a.example/x.m4a")
        self.assertEqual(
            build_podcast.op3_url("https://op3.dev/e/a.example/x.m4a"),
            "https://op3.dev/e/a.example/x.m4a")


if __name__ == "__main__":
    unittest.main()
