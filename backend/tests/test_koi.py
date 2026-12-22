"""The koi of Fast urPal's pond (koi-pond.ts) each keep their own space: once they all swam to one spot and lay in a pile."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
POND = HERE.parents[1] / "frontend/project/lib/jarvis/koi-pond.ts"


@unittest.skipUnless(shutil.which("node"), "needs node")
class Koi(unittest.TestCase):
    def test_they_never_swim_in_a_pile(self):
        ran = subprocess.run(["node", "--no-warnings", str(HERE / "koi_pile.mjs"), str(POND)], capture_output=True, text=True, timeout=60)
        if "ERR_UNKNOWN_FILE_EXTENSION" in ran.stderr:
            self.skipTest("this node can't read TypeScript")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        for name, found in json.loads(ran.stdout).items():
            opening = name.endswith("opens")  # the first 3 seconds, when they come in: it was 37% of them
            self.assertLess(found["pile"], .02 if opening else .002, name)
            self.assertLess(found["over"], .08 if opening else .01, name)
            if "pointer" in name:  # the first koi went to look and lay there curled up: a quarter of the time
                self.assertLess(found["curled"], .2, name)
            self.assertGreater(found["seen"], 1.2, name)  # and it isn't an empty pond


if __name__ == "__main__":
    unittest.main()
