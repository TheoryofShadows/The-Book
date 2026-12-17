import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import audit_page_value


class PageValueAuditTests(unittest.TestCase):
    def test_separates_original_intro_from_source_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "read" / "genesis" / "1" / "index.html"
            page.parent.mkdir(parents=True)
            page.write_text("""<!doctype html><html><head>
<title>Genesis 1</title><meta name="description" content="Creation account">
<link rel="canonical" href="https://thebookandme.com/read/genesis/1/">
</head><body><main><h1>Genesis 1</h1>
<section class="note-block chapter-intro"><h2>About this chapter</h2>
<p>This is original editorial context for the passage.</p></section>
<p>Source text is kept as published.</p>
<section class="note-block chapter-context"><p>Placed in the library chronology.</p></section><section class="note-block library-frame"><p>Unique position in this library.</p></section>
<a href="/read/genesis/">Read Genesis</a></main></body></html>""", encoding="utf-8")
            row = audit_page_value.inspect(str(page), tmp)
            self.assertEqual(row["kind"], "chapter")
            self.assertGreater(row["chapter_intro_words"], 0)
            self.assertGreater(row["chapter_context_words"], 0)
            self.assertGreater(row["library_frame_words"], 0)
            self.assertEqual(row["h1"], 1)
            self.assertTrue(row["canonical"].endswith("/read/genesis/1/"))

    def test_audit_reports_chapter_intro_coverage_without_noindexing(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "read" / "genesis" / "1" / "index.html"
            page.parent.mkdir(parents=True)
            page.write_text('<html><head><title>Genesis</title><link rel="canonical" href="x"></head><body><main><h1>Genesis</h1><p>Verse text.</p></main></body></html>', encoding="utf-8")
            result = audit_page_value.audit(tmp)
            self.assertEqual(result["chapter_pages"], 1)
            self.assertEqual(result["chapter_pages_without_authored_intro"], 1)
            self.assertEqual(result["chapter_pages_with_library_frame"], 0)
            self.assertEqual(result["pages_with_noindex"], 0)


if __name__ == "__main__":
    unittest.main()
