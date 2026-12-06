import json
import io
import os
import subprocess
import sys
import unittest
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from bondengine.batch import MAX_ROW_BYTES, bounded_file_rows, iter_batch


SAMPLE_LINES = Path("data/samples/portfolio.jsonl").read_text(encoding="utf-8").splitlines()


def kill_chunk(_chunk):
    os._exit(7)


class Phase8BatchTests(unittest.TestCase):
    def test_error_is_one_row_and_output_order_matches_workers(self):
        lines = SAMPLE_LINES * 3
        single = list(iter_batch(lines, workers=1))
        parallel = list(iter_batch(lines, workers=4, chunk_size=2))
        self.assertEqual(single, parallel)
        self.assertEqual([json.loads(row)["line"] for row, _ in single], list(range(1, 10)))
        self.assertEqual(sum(ok for _, ok in single), 6)
        self.assertTrue(all(json.loads(row)["error"]["code"] == "UNSUPPORTED_CONVENTION"
                            for row, ok in single if not ok))

    def test_first_result_precedes_input_exhaustion(self):
        consumed = 0

        def counting_lines():
            nonlocal consumed
            for _ in range(1000):
                consumed += 1
                yield SAMPLE_LINES[0]

        stream = iter_batch(counting_lines(), workers=4, chunk_size=10)
        first, ok = next(stream)
        self.assertTrue(ok)
        self.assertEqual(json.loads(first)["line"], 1)
        self.assertLess(consumed, 1000)
        stream.close()

    def test_killed_worker_fails_batch(self):
        with patch("bondengine.batch._run_chunk", kill_chunk):
            with self.assertRaises(BrokenProcessPool):
                list(iter_batch(SAMPLE_LINES, workers=2, chunk_size=1))

    def test_cli_batch_exit_and_counts(self):
        run = subprocess.run([sys.executable, "-m", "bondengine", "batch", "--input",
                              "data/samples/portfolio.jsonl", "--workers", "1"],
                             capture_output=True, text=True,
                             env={**os.environ, "PYTHONPATH": "src"})
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(len(run.stdout.splitlines()), 3)
        self.assertEqual(json.loads(run.stderr), {"errors": 1, "success": 2})

    def test_oversize_row_is_one_error(self):
        rows = list(iter_batch(["x" * (MAX_ROW_BYTES + 1), SAMPLE_LINES[0]], workers=1))
        self.assertEqual(json.loads(rows[0][0])["error"]["code"], "INVALID_REQUEST")
        self.assertTrue(rows[1][1])

    def test_binary_input_rejects_one_bad_utf8_row_and_continues(self):
        content = SAMPLE_LINES[0].encode() + b"\n\xff\n" + SAMPLE_LINES[0].encode() + b"\n"
        for workers in (1, 4):
            with self.subTest(workers=workers):
                rows = list(iter_batch(bounded_file_rows(io.BytesIO(content)), workers=workers,
                                       chunk_size=1))
                self.assertEqual([ok for _, ok in rows], [True, False, True])
                self.assertEqual(json.loads(rows[1][0])["error"]["code"], "INVALID_REQUEST")
                self.assertEqual([json.loads(row)["line"] for row, _ in rows], [1, 2, 3])

    def test_cli_continues_after_invalid_utf8(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "batch.jsonl"
            path.write_bytes(SAMPLE_LINES[0].encode() + b"\n\xff\n" +
                             SAMPLE_LINES[0].encode() + b"\n")
            run = subprocess.run([sys.executable, "-m", "bondengine", "batch", "--input",
                                  str(path), "--workers", "1"], capture_output=True, text=True,
                                 env={**os.environ, "PYTHONPATH": "src"})
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual([json.loads(row)["ok"] for row in run.stdout.splitlines()],
                         [True, False, True])
        self.assertEqual(json.loads(run.stderr), {"errors": 1, "success": 2})

    def test_binary_reader_bounds_a_huge_physical_line(self):
        class BoundedStream(io.BytesIO):
            def readline(self, size=-1):
                self_max = MAX_ROW_BYTES + 2
                if size < 0 or size > self_max:
                    raise AssertionError("unbounded read")
                return super().readline(size)

        content = b"x" * (MAX_ROW_BYTES * 3) + b"\n" + SAMPLE_LINES[0].encode() + b"\n"
        rows = list(iter_batch(bounded_file_rows(BoundedStream(content)), workers=1))
        self.assertEqual(json.loads(rows[0][0])["error"]["code"], "INVALID_REQUEST")
        self.assertTrue(rows[1][1])

    def test_crlf_row_at_normalized_size_limit(self):
        row = b" " * (MAX_ROW_BYTES - 1) + b"\r\n"
        self.assertEqual(list(bounded_file_rows(io.BytesIO(row))),
                         [b" " * (MAX_ROW_BYTES - 1) + b"\n"])

    def test_batch_loads_only_requested_calendar(self):
        with patch("bondengine.service.load_calendar", side_effect=AssertionError("unused calendar")):
            row, ok = next(iter_batch([SAMPLE_LINES[0]], workers=1))
        self.assertTrue(ok, row)

    def test_unexpected_row_error_is_structured(self):
        with patch("bondengine.batch.value", side_effect=RuntimeError("test failure")):
            with patch("bondengine.batch.traceback.print_exc") as traceback_output:
                row, ok = next(iter_batch([SAMPLE_LINES[0]], workers=1))
        self.assertFalse(ok)
        self.assertEqual(json.loads(row)["error"]["code"], "INTERNAL_ERROR")
        traceback_output.assert_called_once()
