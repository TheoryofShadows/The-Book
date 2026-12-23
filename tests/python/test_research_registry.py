import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("build_research", ROOT / "tools" / "build_research.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

MS_SPEC = importlib.util.spec_from_file_location("manuscripts_source", ROOT / "tools" / "manuscripts.py")
MS_MODULE = importlib.util.module_from_spec(MS_SPEC)
MS_SPEC.loader.exec_module(MS_MODULE)


class ResearchRegistryTests(unittest.TestCase):
    def test_registry_has_unique_source_backed_leads(self):
        data = MODULE.load_and_validate()
        ids = [record["id"] for record in data["records"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(ids), 6)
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
            self.assertEqual(len(public_data["records"]), 6)
            audit_data = json.loads((docs / "data" / "research" / "artifact-audits.json").read_text(encoding="utf-8"))
            graph_data = json.loads((docs / "data" / "research" / "relationships.json").read_text(encoding="utf-8"))
            agenda_data = json.loads((docs / "data" / "research" / "agenda.json").read_text(encoding="utf-8"))
            self.assertEqual(len(audit_data["targets"]), 10)
            self.assertIn("bm32544-32644-ancient-sumerian", [item["id"] for item in audit_data["targets"]])
            self.assertIn("mrah-o343-enki-journey", [item["id"] for item in audit_data["targets"]])
            self.assertIn("schoyen-ms3176-3", [item["id"] for item in audit_data["targets"]])
            self.assertIn("cbs-15203", [item["id"] for item in audit_data["targets"]])
            self.assertIn("Great Isaiah Scroll", page)
            self.assertIn("Papyrus Rylands 457", page)
            self.assertIn("Codex Sinaiticus", page)
            self.assertEqual(len(graph_data["nodes"]), 35)
            self.assertEqual(len(graph_data["edges"]), 55)
            self.assertEqual(len(graph_data["case_studies"]), 1)
            family_case = graph_data["case_studies"][0]
            self.assertEqual(family_case["id"], "ananiah-family-archive-elephantine")
            self.assertIn("tamet", family_case["people"])
            self.assertIn("pilti", family_case["people"])
            self.assertIn("jehoishma", family_case["people"])
            self.assertTrue(any(edge["type"] == "adoptive_parent" and edge["to"] == "pilti" for edge in graph_data["edges"]))
            self.assertTrue(any(edge["type"] == "biological_parent" and edge["to"] == "pilti" for edge in graph_data["edges"]))
            self.assertIn("artifact-audits", page)
            self.assertEqual(len(agenda_data["projects"]), 5)
            self.assertIn('id="manuscript-concordances"', page)
            concordance_data = json.loads((docs / "data" / "research" / "concordances" / "schoyen-ms3176-3.json").read_text(encoding="utf-8"))
            self.assertEqual(len(concordance_data["composition_witnesses"]), 4)
            bm_concordance = json.loads((docs / "data" / "research" / "concordances" / "bm32544-32644-ancient-sumerian.json").read_text(encoding="utf-8"))
            bm_witness = bm_concordance["composition_witnesses"][0]
            self.assertEqual(len(bm_witness["line_concordance"]), 8)
            self.assertEqual(len(bm_witness["paratext_concordance"]), 4)
            self.assertIn("according to the Akkadian version", bm_concordance["edition_status"]["translation_status"])
            self.assertIn("Sumerian-only translation", " ".join(bm_witness["open_tasks"]))
            edubba = next(item for item in concordance_data["composition_witnesses"] if item["composition"] == "Edubba C")
            self.assertEqual(edubba["tablet_location"]["column"], "vi–vii")
            self.assertIn("vi 10–11", edubba["composition_line_range"])
            kesh = next(item for item in concordance_data["composition_witnesses"] if item["composition"] == "The Kesh Temple Hymn")
            self.assertIn("line 89", kesh["composition_line_range"])
            self.assertIn("What entered the record after ETCSL?", page)
            dossier_index = json.loads((docs / "data" / "research" / "dossiers-index.json").read_text(encoding="utf-8"))
            self.assertEqual(len(dossier_index), 5)
            self.assertIn("p52", [item["id"] for item in dossier_index])
            schoyen_dossier = json.loads((docs / "data" / "research" / "dossiers" / "schoyen-ms3176-3.json").read_text(encoding="utf-8"))
            cbs_dossier = json.loads((docs / "data" / "research" / "dossiers" / "cbs-15203.json").read_text(encoding="utf-8"))
            self.assertIn("P342642", schoyen_dossier["artifact"]["stable_identifier"])
            self.assertIn("P269759", cbs_dossier["artifact"]["stable_identifier"])
            mrah_dossier = json.loads((docs / "data" / "research" / "dossiers" / "mrah-o343-enki-journey.json").read_text(encoding="utf-8"))
            self.assertIn("P272762", mrah_dossier["artifact"]["stable_identifier"])
            bm_dossier = json.loads((docs / "data" / "research" / "dossiers" / "bm32544-32644-ancient-sumerian.json").read_text(encoding="utf-8"))
            self.assertIn("P562052", bm_dossier["artifact"]["stable_identifier"])
            self.assertIn("according to the Akkadian version", bm_dossier["textual_audit"]["translation_status"])
            self.assertIn("not a newly discovered composition", mrah_dossier["novelty_status"].lower())
            self.assertIn("not a new composition", schoyen_dossier["novelty_status"].lower())
            p52_dossier = json.loads((docs / "data" / "research" / "dossiers" / "p52.json").read_text(encoding="utf-8"))
            self.assertEqual(p52_dossier["artifact"]["stable_identifier"], "P. Ryl. Gr. 457")
            self.assertIn("/data/research/dossiers/p52.json", page)
            self.assertIn("https://thebookandme.com/discover/", sitemap)

    def test_p52_is_added_to_the_existing_john_manuscript_panel(self):
        self.assertIn("rylands-p52", MS_MODULE.WITNESSES)
        self.assertIn("rylands-p52", MS_MODULE.WORKS["john"])
        witness = MS_MODULE.WITNESSES["rylands-p52"]
        self.assertEqual(witness["url"], "https://manuscripts.csntm.org/manuscript/View/GA_P52")
        self.assertIn("does not by itself establish", witness["why"])

    def test_research_agenda_has_testable_questions_and_sources(self):
        agenda = MODULE.load_agenda()
        self.assertEqual(len(agenda["projects"]), 5)
        for project in agenda["projects"]:
            self.assertTrue(project["question"])
            self.assertTrue(project["method"])
            self.assertTrue(project["deliverable"])
            self.assertTrue(all(url.startswith("https://") for url in project["sources"]))

    def test_dossiers_are_versioned_and_source_backed(self):
        dossiers = MODULE.load_dossiers()
        self.assertEqual(len(dossiers), 5)
        self.assertIn("cbs-15203", [d["id"] for d in dossiers])
        self.assertIn("schoyen-ms3176-3", [d["id"] for d in dossiers])
        concordances = MODULE.load_concordances()
        self.assertEqual({item["id"] for item in concordances}, {
            "schoyen-ms3176-3", "mrah-o343-enki-journey",
            "bm32544-32644-ancient-sumerian", "ushum-gud-nu-a"
        })
        self.assertIn("mrah-o343-enki-journey", [d["id"] for d in dossiers])
        self.assertIn("bm32544-32644-ancient-sumerian", [d["id"] for d in dossiers])
        dossier_ids = {d["id"] for d in dossiers}
        self.assertIn("p52", dossier_ids)
        p52 = next(d for d in dossiers if d["id"] == "p52")
        self.assertTrue(all(url.startswith("https://") for url in p52["sources_checked"]))
        self.assertIn("not a new discovery", p52["novelty_status"].lower())

    def test_relationship_graph_has_only_resolved_nodes_and_cited_edges(self):
        graph = MODULE.load_graph()
        known = {node["id"] for node in graph["nodes"]}
        self.assertGreaterEqual(len(graph["edges"]), 50)
        self.assertEqual(len(graph["case_studies"]), 1)
        for edge in graph["edges"]:
            self.assertIn(edge["from"], known)
            self.assertIn(edge["to"], known)
            self.assertTrue(edge["source"].startswith("https://"))

    def test_artifact_audit_queue_is_identifier_based_and_cautious(self):
        audits = MODULE.load_audits()
        ids = [target["id"] for target in audits["targets"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(target["identifier"] for target in audits["targets"]))
        self.assertTrue(all(target["questions"] for target in audits["targets"]))
        self.assertTrue(all(target["novelty"] != "new discovery" for target in audits["targets"]))

    def test_artifact_audit_rejects_duplicate_ids_and_unsupported_novelty(self):
        audits = MODULE.load_audits()
        audits["targets"].append(dict(audits["targets"][0]))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad-audits.json"
            path.write_text(json.dumps(audits), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                MODULE.load_audits(path)
        audits = MODULE.load_audits()
        audits["targets"][0]["novelty"] = "new discovery"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad-audits.json"
            path.write_text(json.dumps(audits), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "novelty"):
                MODULE.load_audits(path)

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
