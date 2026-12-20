import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("build_research", ROOT / "tools" / "build_research.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ResearchRegistryTests(unittest.TestCase):
    def test_registry_has_unique_source_backed_leads(self):
        data = MODULE.load_and_validate()
        ids = [record["id"] for record in data["records"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(ids), 4)
        self.assertTrue(all(record["catalogue_url"].startswith("https://") for record in data["records"]))
        self.assertTrue(all(record["next_steps"] for record in data["records"]))
        self.assertTrue(all(record["translation_status"] != "untranslated" for record in data["records"]))

    def test_build_is_static_searchable_and_adds_sitemap_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp)
            (docs / "sitemap.xml").write_text(
                '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                '<url><loc>https://thebookandme.com/</loc></url></urlset>',
                encoding="utf-8")
            MODULE.build(ROOT / "source" / "research" / "records.json", docs)
            page = (docs / "discover" / "index.html").read_text(encoding="utf-8")
            public_data = json.loads((docs / "data" / "research" / "records.json").read_text(encoding="utf-8"))
            sitemap = (docs / "sitemap.xml").read_text(encoding="utf-8")
            self.assertIn('rel="canonical" href="https://thebookandme.com/discover/"', page)
            self.assertIn('id="research-search"', page)
            self.assertIn("untranslated", page.lower())
            self.assertEqual(len(public_data["records"]), 4)
            self.assertIn("https://thebookandme.com/discover/", sitemap)

    def test_rejects_duplicate_ids_and_unqualified_untranslated_claim(self):
        data = MODULE.load_and_validate()
        data["records"].append(dict(data["records"][0]))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                MODULE.load_and_validate(path)
        data = MODULE.load_and_validate()
        data["records"][0]["translation_status"] = "untranslated"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "translation status"):
                MODULE.load_and_validate(path)


if __name__ == "__main__":
    unittest.main()
