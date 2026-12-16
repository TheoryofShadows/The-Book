import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_pages


class WorkDescriptionTests(unittest.TestCase):
    def test_repeated_source_note_is_distinguished_by_work_name(self):
        note = ("Absent from the 1885 printing this volume otherwise follows; "
                "supplied here from the 1870 edition of the same Roberts-Donaldson translation.")
        one = build_pages.named_work_description("Similitude 1", note)
        two = build_pages.named_work_description("Similitude 2", note)
        self.assertNotEqual(one, two)
        self.assertTrue(one.startswith("Similitude 1:"))
        self.assertTrue(two.startswith("Similitude 2:"))
        self.assertLessEqual(len(one), 160)
        self.assertLessEqual(len(two), 160)


if __name__ == "__main__":
    unittest.main()
