import argparse, json, sys
from pathlib import Path
from .errors import BondError
from .parsing import parse_json
from .service import value

def main() -> int:
    parser = argparse.ArgumentParser(description="High precision bond engine")
    parser.add_argument("command", choices=("price", "demo"))
    parser.add_argument("--input", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "demo":
            path = args.input or Path(__file__).resolve().parents[2] / "data" / "samples" / "bond.json"
            raw = json.loads(path.read_text(encoding="utf-8"))
            print(json.dumps(value(raw), sort_keys=True, separators=(",", ":"), allow_nan=False))
            rejected = dict(raw, instrument=dict(raw["instrument"], day_count_convention="ACT_ACT_ISDA"))
            try:
                value(rejected)
            except BondError as exc:
                print(json.dumps({"ok": False, "error": exc.as_dict()}, sort_keys=True, separators=(",", ":")))
            return 0
        else:
            if not args.input: parser.error("price requires --input")
            raw = parse_json(args.input.read_text(encoding="utf-8"))
        print(json.dumps(value(raw), sort_keys=True, separators=(",", ":"), allow_nan=False))
        return 0
    except BondError as exc:
        print(json.dumps({"ok": False, "error": exc.as_dict()}, sort_keys=True), file=sys.stderr)
        return 2
    except Exception as exc:
        print(json.dumps({"ok": False, "error": {"code": "INTERNAL_ERROR", "message": str(exc)}}, sort_keys=True), file=sys.stderr)
        return 1

if __name__ == "__main__": sys.exit(main())
