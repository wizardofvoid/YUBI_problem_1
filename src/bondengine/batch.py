"""Bounded, ordered JSON Lines valuation with optional spawned workers."""

import json
import sys
import traceback
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from itertools import islice
from multiprocessing import get_context

from .cache import ContractCache
from .errors import BondError
from .parsing import parse_json
from .service import value


MAX_ROW_BYTES = 1_000_000
_worker_cache = None
_worker_calendars = None


def _init_worker():
    global _worker_cache, _worker_calendars
    _worker_cache = ContractCache()
    _worker_calendars = {}


def _process_record(record, cache, calendars):
    number, line = record
    try:
        if line is None or len(line if isinstance(line, bytes) else line.encode("utf-8")) > MAX_ROW_BYTES:
            raise BondError("INVALID_REQUEST", "Batch row exceeds size limit")
        if isinstance(line, bytes):
            try:
                line = line.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise BondError("INVALID_REQUEST", "Batch row is not valid UTF-8") from exc
        result = {"line": number, "ok": True,
                  "result": value(parse_json(line), cache=cache, calendars=calendars)}
        encoded = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except BondError as exc:
        result = {"line": number, "ok": False, "error": exc.as_dict()}
        encoded = json.dumps(result, sort_keys=True, separators=(",", ":"))
    except Exception:
        traceback.print_exc(file=sys.stderr)
        result = {"line": number, "ok": False,
                  "error": {"code": "INTERNAL_ERROR", "message": "Unexpected row failure"}}
        encoded = json.dumps(result, sort_keys=True, separators=(",", ":"))
    return encoded, result["ok"]


def _run_chunk(chunk):
    return [_process_record(record, _worker_cache, _worker_calendars) for record in chunk]


def _chunks(records, size):
    while chunk := tuple(islice(records, size)):
        yield chunk


def _bounded_records(lines):
    for number, line in enumerate(lines, 1):
        yield number, line if line is not None and len(line) <= MAX_ROW_BYTES else None


def bounded_file_rows(stream):
    """Read LF-delimited rows, normalizing CRLF within a bounded read."""
    while fragment := stream.readline(MAX_ROW_BYTES + 2):
        line = fragment[:-2] + b"\n" if fragment.endswith(b"\r\n") else fragment
        if len(line) > MAX_ROW_BYTES:
            if not fragment.endswith(b"\n"):
                while remainder := stream.readline(MAX_ROW_BYTES + 2):
                    if remainder.endswith(b"\n"):
                        break
            yield None
        else:
            yield line


def iter_batch(lines, workers: int = 1, chunk_size: int = 200):
    if type(workers) is not int or workers < 1 or type(chunk_size) is not int or chunk_size < 1:
        raise ValueError("workers and chunk_size must be positive integers")
    if workers == 1:
        cache = ContractCache()
        calendars = {}
        for record in _bounded_records(lines):
            yield _process_record(record, cache, calendars)
        return
    with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn"),
                             initializer=_init_worker) as pool:
        pending = deque()
        for chunk in _chunks(_bounded_records(lines), chunk_size):
            pending.append(pool.submit(_run_chunk, chunk))
            if len(pending) >= 2 * workers:
                yield from pending.popleft().result()
        while pending:
            yield from pending.popleft().result()
