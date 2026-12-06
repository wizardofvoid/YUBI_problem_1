"""Shared provenance for performance measurements."""

import ctypes
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path


def ram_bytes():
    if os.name == "nt":
        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
                        ("total_physical", ctypes.c_ulonglong),
                        ("available_physical", ctypes.c_ulonglong),
                        ("total_page", ctypes.c_ulonglong), ("available_page", ctypes.c_ulonglong),
                        ("total_virtual", ctypes.c_ulonglong),
                        ("available_virtual", ctypes.c_ulonglong),
                        ("available_extended_virtual", ctypes.c_ulonglong)]
        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        return status.total_physical if ctypes.windll.kernel32.GlobalMemoryStatusEx(
            ctypes.byref(status)) else None
    try:
        return os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    except (ValueError, OSError, AttributeError):
        return None


def provenance(root: Path, benchmark: Path, inputs: list[Path]):
    source = hashlib.sha256()
    for path in sorted((root / "src").rglob("*.py")) + [benchmark, Path(__file__)]:
        source.update(path.relative_to(root).as_posix().encode())
        source.update(path.read_bytes())
    def git(*args):
        try:
            return subprocess.check_output(("git", *args), cwd=root, text=True,
                                           stderr=subprocess.DEVNULL).strip()
        except (OSError, subprocess.CalledProcessError):
            return None
    return {"source_sha256": source.hexdigest(), "git_head": git("rev-parse", "HEAD"),
            "git_dirty_paths": (git("status", "--porcelain") or "").splitlines(),
            "invocation": [sys.executable, *sys.argv],
            "inputs_sha256": {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
                              for path in inputs},
            "hardware": {"platform": platform.platform(), "processor": platform.processor(),
                         "logical_cores": os.cpu_count(), "ram_bytes": ram_bytes(),
                         "python": platform.python_version()}}


def write_evidence(path: Path, report: dict, provenance_data: dict,
                   samples: dict, verification: dict):
    """Publish the verified summary and its audit as one atomic artifact."""
    evidence = {**report, "audit": {"provenance": provenance_data,
                                    "latency_samples_ms": samples,
                                    "correctness_verification": verification}}
    content = json.dumps(evidence, indent=2, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         dir=path.parent, prefix=f".{path.stem}-",
                                         suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
