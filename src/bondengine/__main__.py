import argparse, json, sys
from pathlib import Path
from .errors import BondError
from .parsing import parse_json
from .service import value
from .demand import estimate
from .batch import bounded_file_rows, iter_batch

def main() -> int:
    parser = argparse.ArgumentParser(description="High precision bond engine")
    parser.add_argument("command", choices=("price", "yield", "demand", "batch", "demo"))
    parser.add_argument("--input", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    try:
        if args.command == "batch":
            if not args.input: parser.error("batch requires --input")
            if args.workers < 1: parser.error("--workers must be positive")
            counts = {"success": 0, "errors": 0}
            with args.input.open("rb") as stream:
                for row, ok in iter_batch(bounded_file_rows(stream), workers=args.workers):
                    print(row, flush=True)
                    counts["success" if ok else "errors"] += 1
            print(json.dumps(counts, sort_keys=True), file=sys.stderr)
            return 0
        if args.command == "demand":
            if not args.input: parser.error("demand requires --input")
            print(json.dumps(estimate(parse_json(args.input.read_text(encoding="utf-8"))), sort_keys=True, separators=(",", ":"), allow_nan=False))
            return 0
        if args.command == "demo":
            path = args.input or Path(__file__).resolve().parents[2] / "data" / "samples" / "bond.json"
            raw = parse_json(path.read_text(encoding="utf-8"))
            success = value(raw)
            curve_path = Path(__file__).resolve().parents[2] / "data" / "samples" / "curve.json"
            curve_success = value(parse_json(curve_path.read_text(encoding="utf-8")))
            rejected = dict(raw, instrument=dict(raw["instrument"], day_count_convention="ACT/ACT"))
            try:
                value(rejected)
            except BondError as exc:
                print(json.dumps(success, sort_keys=True, separators=(",", ":"), allow_nan=False))
                print(json.dumps(curve_success, sort_keys=True, separators=(",", ":"), allow_nan=False))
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
