"""Publication guarantees for saved benchmark evidence."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
from evidence import write_evidence


class EvidenceTests(unittest.TestCase):
    def test_summary_and_audit_are_published_together(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.json"
            write_evidence(path, {"workloads": {"price": 1}}, {"git_head": "abc"},
                           {"price": [0.1]}, {"prices_equal": True})
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["workloads"], {"price": 1})
            self.assertEqual(saved["audit"]["provenance"]["git_head"], "abc")
            self.assertTrue(saved["audit"]["correctness_verification"]["prices_equal"])
            self.assertEqual(list(Path(directory).iterdir()), [path])

    def test_failed_publication_keeps_previous_complete_result(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.json"
            path.write_text('{"previous": true}\n', encoding="utf-8")
            with patch("evidence.os.replace", side_effect=OSError("publish failed")):
                with self.assertRaises(OSError):
                    write_evidence(path, {"new": True}, {}, {}, {})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")),
                             {"previous": True})
            self.assertEqual(list(Path(directory).iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
