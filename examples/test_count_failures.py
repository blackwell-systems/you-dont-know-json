import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("jq") and shutil.which("bash"),
                     "the shell example requires jq and Bash")
class PipelineTest(unittest.TestCase):
    def test_failure_counts(self):
        script = Path(__file__).with_name("count_failures.sh")
        result = subprocess.run(["bash", str(script)], check=True,
                                text=True, capture_output=True)
        self.assertEqual([row.split() for row in result.stdout.splitlines()],
                         [["2", "400"], ["1", "403"]])
