import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent


class LoadConfigTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()

    def write(self, relative, config):
        path = self.home / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(config))

    def load_config(self):
        # triage.py fixes its config path from HOME at import, so each load runs in its own process.
        result = subprocess.run(
            [sys.executable, "-c", "import json, triage; print(json.dumps(triage.load_config()))"],
            cwd=SCRIPTS,
            env={**os.environ, "HOME": str(self.home)},
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_reads_its_config_next_to_its_state(self):
        self.write(".claude/pr-triage/config.json", {"human_threshold": 77, "clone_roots": []})

        config = self.load_config()

        self.assertEqual(config["human_threshold"], 77)
        self.assertEqual(config["profile_since"], "6.months")

    def test_ignores_a_config_left_in_the_harness_dir(self):
        self.write(".claude/harness/pr-triage.json", {"human_threshold": 77, "clone_roots": []})
        self.write(".claude/pr-triage/config.json", {"clone_roots": []})

        config = self.load_config()

        self.assertEqual(config["human_threshold"], 50)


if __name__ == "__main__":
    unittest.main()
