"""Built pages ask for the reader's files by a hash of their bytes.

A phone that kept an old assets/app.js must ask for a new address once the
file changes, or it runs yesterday's reader against today's page. The deploy
writes ?v=<hash> onto those references (tools/stamp_assets.py); these checks
hold that the stamp is written, follows the bytes, and leaves the single-file
offline copy alone.
"""
import hashlib
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import stamp_assets  # noqa: E402


def short(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()[:8]


class Stamp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.site = os.path.join(self.dir, "docs")
        os.makedirs(os.path.join(self.site, "assets"))
        os.makedirs(os.path.join(self.site, "read", "genesis", "1"))
        for name, body in (("app.js", "// reader\n"), ("app.css", "body{}\n"),
                           ("startup-guard.js", "// guard\n")):
            with open(os.path.join(self.site, "assets", name), "w") as fh:
                fh.write(body)
        self.write("index.html",
                   '<link rel="stylesheet" href="assets/app.css">\n'
                   '<script src="assets/startup-guard.js"></script>\n'
                   '<script src="assets/app.js"></script>\n')
        self.write("read/genesis/1/index.html",
                   '<link rel="stylesheet" href="../../../assets/app.css">\n')
        self.write("404.html",
                   '<link rel="stylesheet" href="https://thebookandme.com/assets/app.css">\n')
        self.write("the-book.html", '<script src="assets/app.js"></script>\n')

    def tearDown(self):
        shutil.rmtree(self.dir)

    def write(self, rel, body):
        with open(os.path.join(self.site, rel), "w") as fh:
            fh.write(body)

    def read(self, rel):
        with open(os.path.join(self.site, rel)) as fh:
            return fh.read()

    def test_index_is_stamped_with_each_files_own_hash(self):
        stamp_assets.stamp(self.site)
        home = self.read("index.html")
        for name in ("app.js", "app.css", "startup-guard.js"):
            h = short(os.path.join(self.site, "assets", name))
            self.assertIn('assets/%s?v=%s"' % (name, h), home)
        self.assertIn('href="../../../assets/app.css?v=%s"'
                      % short(os.path.join(self.site, "assets", "app.css")),
                      self.read("read/genesis/1/index.html"))
        self.assertIn('https://thebookandme.com/assets/app.css?v=', self.read("404.html"))

    def test_stamp_changes_when_app_js_changes_and_only_then(self):
        stamp_assets.stamp(self.site)
        before = self.read("index.html")
        stamp_assets.stamp(self.site)
        self.assertEqual(before, self.read("index.html"), "restamping must be a no-op")
        css_before = short(os.path.join(self.site, "assets", "app.css"))
        with open(os.path.join(self.site, "assets", "app.js"), "a") as fh:
            fh.write("// changed\n")
        stamp_assets.stamp(self.site)
        after = self.read("index.html")
        self.assertNotEqual(before, after)
        self.assertIn('assets/app.js?v=%s"' % short(os.path.join(self.site, "assets", "app.js")), after)
        self.assertEqual(after.count("?v="), 3, after)
        self.assertIn('assets/app.css?v=%s"' % css_before, after)

    def test_single_file_copy_is_left_alone(self):
        stamp_assets.stamp(self.site)
        self.assertEqual(self.read("the-book.html"), '<script src="assets/app.js"></script>\n')

    def test_deploy_and_worker_use_it(self):
        with open(os.path.join(ROOT, "tools", "deploy_cloudflare.py")) as fh:
            deploy = fh.read()
        self.assertLess(deploy.index('"tools/minify_assets.py"'), deploy.index('"tools/stamp_assets.py"'))
        self.assertLess(deploy.index('"tools/stamp_assets.py"'), deploy.index('"tools/build_sw.py"'))
        self.assertLess(deploy.index('"tools/build_standalone.py"'), deploy.index('"tools/stamp_assets.py"'))
        with open(os.path.join(ROOT, "tools", "build_sw.py")) as fh:
            self.assertIn("ignoreSearch: true", fh.read())

    def test_committed_index_is_not_stamped(self):
        with open(os.path.join(ROOT, "docs", "index.html")) as fh:
            home = fh.read()
        self.assertIn('<script src="assets/app.js"></script>', home)


if __name__ == "__main__":
    unittest.main()
