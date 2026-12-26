"""检查轨迹溯源、数值约束与独立参考结果。只读 JSON，不执行作品代码。"""
from __future__ import annotations

import argparse
import json
import math
from datetime import datetime
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path: Path):
    def unique(items):
        obj = {}
        for key, value in items:
            require(key not in obj, f"duplicate JSON key: {key}")
            obj[key] = value
        return obj

    obj = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    # 同时拒绝 NaN、Infinity 和溢出为 inf 的指数。
    json.dumps(obj, allow_nan=False)
    return obj


def field(obj, path):
    for key in path.split("."):
        if isinstance(obj, dict) and key in obj:
            obj = obj[key]
        elif isinstance(obj, list) and key.isdigit() and int(key) < len(obj):
            obj = obj[int(key)]
        else:
            raise ValueError(f"unknown field: {path}")
    return obj


def numeric(x):
    return type(x) in (int, float) and math.isfinite(x)


def numbers(obj):
    if isinstance(obj, list):
        require(obj, "empty numeric series")
        for item in obj:
            yield from numbers(item)
    else:
        require(numeric(obj), f"expected a finite number, got {str(obj)[:60]}")
        yield obj


def validate(trace):
    require(isinstance(trace, dict), "expected trace object")
    meta = field(trace, "meta")
    require(isinstance(meta, dict), "expected meta object")
    for key in ("algorithm", "source_ref", "generated_at"):
        value = field(meta, key)
        require(isinstance(value, str) and value.strip(), f"invalid meta.{key}")
    datetime.fromisoformat(meta["generated_at"].replace("Z", "+00:00"))
    require("paper_doi" in meta and "seed" in meta, "missing paper_doi or seed (use null if inapplicable)")
    require(isinstance(meta.get("params"), dict), "expected meta.params object")
    require(len(trace) > 1, "trace has no data")
    n = meta.get("n_samples")
    if n is not None:
        require(type(n) is int and n > 0, "invalid n_samples")
        for key in ("points", "labels"):
            if key in trace:
                require(isinstance(trace[key], list) and len(trace[key]) == n, f"{key}: n_samples mismatch")
    checks = meta.get("checks", [])
    require(isinstance(checks, list), "expected meta.checks array")
    for rule in checks:
        require(isinstance(rule, dict) and isinstance(rule.get("path"), str), "missing check path")
        path = rule["path"]
        data = field(trace, path)
        ops = set(rule) - {"path", "atol"}
        require(ops and ops <= {"min", "max", "sum", "row_sum", "length"}, f"{path}: invalid checks {ops}")
        tol = rule.get("atol", 1e-8)
        require(numeric(tol) and tol >= 0, f"{path}: invalid tolerance")
        for op in ops:
            value = rule[op]
            require(numeric(value), f"{path}: invalid {op}")
            if op == "length":
                require(isinstance(data, list) and len(data) == value, f"{path}: expected length {value}")
            elif op == "row_sum":
                require(isinstance(data, list) and data, f"{path}: missing rows")
                for i, row in enumerate(data):
                    require(isinstance(row, list) and abs(math.fsum(numbers(row)) - value) <= tol,
                            f"{path}[{i}]: row_sum != {value}")
            else:
                actual = {"min": min, "max": max, "sum": math.fsum}[op](numbers(data))
                ok = {"min": actual >= value - tol, "max": actual <= value + tol,
                      "sum": abs(actual - value) <= tol}[op]
                require(ok, f"{path}: {op} got {actual}, constraint {value}")
    return len(checks)


def compare(a, b, path="$", atol=0.0):
    """比较完整结构，区分布尔值和数字。默认只接受相等的数字。"""
    if isinstance(a, dict) and isinstance(b, dict):
        require(a.keys() == b.keys(), f"{path}: differing keys {a.keys() ^ b.keys()}")
        for key in a:
            compare(a[key], b[key], f"{path}.{key}", atol)
    elif isinstance(a, list) and isinstance(b, list):
        require(len(a) == len(b), f"{path}: length {len(a)} != {len(b)}")
        for i, (x, y) in enumerate(zip(a, b)):
            compare(x, y, f"{path}[{i}]", atol)
    elif numeric(a) and numeric(b):
        require(abs(a - b) <= atol, f"{path}: {a} != {b}")
    elif type(a) != type(b) or a != b:
        raise ValueError(f"{path}: {str(a)[:60]} != {str(b)[:60]}")


def partition(labels):
    """按首次出现顺序重编号，保留约定的噪声标签 -1。"""
    require(isinstance(labels, list) and labels, "expected non-empty labels")
    ids = {}
    result = []
    for label in labels:
        require(type(label) in (int, str), "expected integer or string labels")
        result.append(-1 if label == -1 else ids.setdefault(label, len(ids)))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--compare", action="append", default=[], metavar="PATH")
    parser.add_argument("--partition", action="append", default=[], metavar="PATH")
    parser.add_argument("--atol", type=float, default=1e-8)
    args = parser.parse_args()
    if bool(args.reference) != bool(args.compare or args.partition):
        parser.error("--reference requires --compare or --partition and vice versa")
    if not numeric(args.atol) or args.atol < 0:
        parser.error("invalid --atol")
    try:
        trace = read_json(args.trace)
        count = validate(trace)
        if args.reference:
            ref = read_json(args.reference)
            for key in args.compare:
                compare(field(trace, key), field(ref, key), key, args.atol)
            for key in args.partition:
                compare(partition(field(trace, key)), partition(field(ref, key)), key)
        print(f"PASS: trace structure, {count} constraint groups, "
              f"{len(args.compare) + len(args.partition)} reference comparisons")
    except (ValueError, OSError, OverflowError) as exc:
        parser.exit(1, f"FAIL: {exc}\n")


if __name__ == "__main__":
    main()
