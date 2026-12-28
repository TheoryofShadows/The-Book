"""Run the Google Analytics checks with the Python unit tests in CI."""
import os
import shutil
import subprocess
import unittest

import _tools

class GA4Tests(unittest.TestCase):
    @unittest.skipIf(shutil.which("node") is None, "node is not installed")
    def test_live_host_and_funnel_events(self):
        script = os.path.join(_tools.ROOT, "tests", "ga4.test.js")
        out = subprocess.run(["node", script], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
