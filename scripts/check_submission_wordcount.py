"""Fail before the assignment's 800-word submission limit is approached."""

from pathlib import Path

submission = Path(__file__).resolve().parents[1] / "SUBMISSION.md"
words = len(submission.read_text(encoding="utf-8").split())
print(f"SUBMISSION.md: {words} words (800 maximum; 720-word project gate)")
if words > 720:
    raise SystemExit(1)
