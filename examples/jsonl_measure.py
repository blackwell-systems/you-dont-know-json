"""Reproducible comparison of two specific Python consumption strategies."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import tracemalloc

from jsonl_records import profiles, records


# tag::consumers[]
def array_count(path):
    with open(path, encoding="utf-8") as source:
        rows = json.load(source)
        return len(rows), sum(row["verified"] for row in rows)


def line_count(path):
    total = verified = 0
    with open(path, "rb") as source:
        for record in records(source, require_lf=True):
            if record.issue:
                raise ValueError(record.issue)
            total += 1
            verified += record.value["verified"]
    return total, verified
# end::consumers[]


def generate(root, count):
    array = root / "profiles.json"
    lines = root / "profiles.jsonl"
    with array.open("wb") as a, lines.open("wb") as b:
        a.write(b"[")
        for i, row in enumerate(profiles(count)):
            data = json.dumps(row, separators=(",", ":")).encode()
            if i:
                a.write(b",")
            a.write(data)
            b.write(data + b"\n")
        a.write(b"]")
    return array, lines


def measure(mode, path):
    tracemalloc.start()
    count, verified = (array_count if mode == "array"
                       else line_count)(path)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"count": count, "verified": verified,
            "peak_bytes": peak, "file_bytes": path.stat().st_size}


def run(counts):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for count in counts:
            a, b = generate(root, count)
            results = {}
            for mode, path in (("array", a), ("lines", b)):
                output = subprocess.check_output([
                    sys.executable, "-B", __file__, "--mode", mode,
                    "--path", str(path)
                ], text=True)
                results[mode] = json.loads(output)
            assert results["array"]["count"] == results["lines"]["count"]
            assert results["array"]["verified"] == results["lines"]["verified"]
            print(json.dumps({"records": count, **results},
                             sort_keys=True), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["array", "lines"])
    p.add_argument("--path", type=Path)
    p.add_argument("--counts", type=int, nargs="+",
                   default=[1000, 10000, 100000])
    args = p.parse_args()
    if args.mode:
        print(json.dumps(measure(args.mode, args.path)))
    else:
        run(args.counts)
