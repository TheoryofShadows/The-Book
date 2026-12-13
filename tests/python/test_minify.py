"""tools/minify_assets.py leaves a file alone unless it has a smaller, non-empty result."""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import minify_assets  # noqa: E402


class Minify(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.dir, "assets"))
        self.js = os.path.join(self.dir, "assets", "app.js")
        self.src = b"// comment\nvar answer = 1;\n"
        with open(self.js, "wb") as fh:
            fh.write(self.src)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def read(self):
        with open(self.js, "rb") as fh:
            return fh.read()

    def test_a_missing_minifier_changes_nothing(self):
        with mock.patch.object(minify_assets, "command", return_value=None):
            self.assertEqual(minify_assets.main(self.dir), 0)
        self.assertEqual(self.read(), self.src)

    def test_a_failing_minifier_changes_nothing(self):
        with mock.patch.object(minify_assets, "command", return_value=["false"]):
            minify_assets.main(self.dir)
        self.assertEqual(self.read(), self.src)

    def test_a_real_minifier_keeps_the_top_level_name(self):
        if minify_assets.command() is None:
            self.skipTest("no esbuild or npx")
        minify_assets.main(self.dir)
        out = self.read()
        self.assertIn(b"answer", out)
        self.assertNotIn(b"comment", out)


if __name__ == "__main__":
    unittest.main()
