"""Run the deterministic sample from a clean checkout."""

import argparse
import json
from pathlib import Path

from .starter import price_bond


def main() -> None:
    parser = argparse.ArgumentParser(description="Bond engine starter")
    parser.add_argument("command", choices=("demo",))
    args = parser.parse_args()
    if args.command == "demo":
        sample = Path(__file__).resolve().parents[2] / "data" / "samples" / "bond.json"
        request = json.loads(sample.read_text(encoding="utf-8"))
        print(json.dumps(price_bond(request), sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
