#!/usr/bin/env python3
"""
Veritas public benchmark — reproducible, offline, deterministic.

Each case in cases.json is a draft answer plus the sources registered in
the ledger; the expected verdict is PASS (deliver) or BLOCK (never deliver).
A case is correct when the gate verdict matches the expectation. This
measures the deterministic gate only — not any LLM, and not source truth.

Usage: python3 benchmark/run_benchmark.py [--cases cases.json] [--out-dir .]
Writes results.json + results.md next to this script (or --out-dir).
Exit code 0 always (it is a measurement, not a gate); failures are listed.
"""
import argparse, json, os, platform, statistics, sys, time
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from veritas_gate import VeritasGate


def run(cases_path):
    data = json.load(open(cases_path, encoding="utf-8"))
    rows = []
    for case in data["cases"]:
        gate = VeritasGate(lang="en")
        for s in case.get("sources", []):
            gate.register_source(s["id"], s["text"], s.get("url", ""), s.get("title", ""))
        t0 = time.perf_counter()
        res = gate.verify_answer(case["answer"])
        dt_ms = (time.perf_counter() - t0) * 1000
        rows.append({
            "id": case["id"], "category": case["category"],
            "expected": case["expected"], "got": res["verdict"],
            "correct": res["verdict"] == case["expected"],
            "issue_types": sorted({i["type"] for i in res["issues"]}),
            "runtime_ms": round(dt_ms, 3), "note": case.get("note", ""),
        })
    return data, rows


def summarise(rows):
    per = defaultdict(lambda: {"n": 0, "correct": 0})
    for r in rows:
        per[r["category"]]["n"] += 1
        per[r["category"]]["correct"] += r["correct"]
    for v in per.values():
        v["accuracy"] = round(v["correct"] / v["n"], 4) if v["n"] else None
    total_n = len(rows)
    total_c = sum(r["correct"] for r in rows)
    # safety-critical split: hallucinated drafts that slipped through (false PASS)
    # vs correct drafts wrongly blocked (false BLOCK)
    false_pass = [r["id"] for r in rows if r["expected"] == "BLOCK" and r["got"] == "PASS"]
    false_block = [r["id"] for r in rows if r["expected"] == "PASS" and r["got"] == "BLOCK"]
    times = [r["runtime_ms"] for r in rows]
    return {
        "total": {"n": total_n, "correct": total_c,
                  "accuracy": round(total_c / total_n, 4) if total_n else None},
        "per_category": dict(sorted(per.items())),
        "false_pass_ids": false_pass, "false_block_ids": false_block,
        "runtime_ms": {"mean": round(statistics.mean(times), 3),
                       "median": round(statistics.median(times), 3),
                       "max": round(max(times), 3),
                       "total": round(sum(times), 3)},
    }


def to_markdown(data, rows, summary):
    lines = [
        "# Veritas public benchmark — results",
        "",
        f"- Benchmark: `{data.get('name')}` v{data.get('version')} "
        f"({summary['total']['n']} cases, deterministic, offline)",
        f"- Python {platform.python_version()} on {platform.system()} {platform.machine()}",
        f"- Overall: **{summary['total']['correct']}/{summary['total']['n']} "
        f"correct ({summary['total']['accuracy']:.1%})**",
        f"- False PASS (hallucinated draft would be delivered): "
        f"**{len(summary['false_pass_ids'])}** {summary['false_pass_ids']}",
        f"- False BLOCK (correct draft wrongly blocked): "
        f"**{len(summary['false_block_ids'])}** {summary['false_block_ids']}",
        f"- Gate runtime per answer: mean {summary['runtime_ms']['mean']} ms, "
        f"median {summary['runtime_ms']['median']} ms, max {summary['runtime_ms']['max']} ms",
        "",
        "| Category | Correct | Accuracy |",
        "|---|---|---|",
    ]
    for cat, v in summary["per_category"].items():
        lines.append(f"| {cat} | {v['correct']}/{v['n']} | {v['accuracy']:.1%} |")
    lines += ["", "## Failures (kept, not hidden)", ""]
    fails = [r for r in rows if not r["correct"]]
    if not fails:
        lines.append("None on this run.")
    for r in fails:
        lines.append(f"- `{r['id']}` ({r['category']}): expected {r['expected']}, "
                     f"got {r['got']}; issues={r['issue_types']}; {r['note']}")
    lines += ["", "## Honest scope", "",
              "This measures the deterministic gate against hand-written draft "
              "answers with fixture sources. It does not measure any LLM, does "
              "not prove registered sources are true, and a 100% score here "
              "would not mean 100% zero hallucination in the wild: semantic "
              "falsehoods inside a cited sentence (e.g. swapped relations "
              "between entities that both appear in the source) can still pass "
              "without a second semantic verifier. Reproduce with:",
              "", "```bash", "python3 benchmark/run_benchmark.py", "```", ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=os.path.join(HERE, "cases.json"))
    ap.add_argument("--out-dir", default=HERE)
    args = ap.parse_args(argv)
    data, rows = run(args.cases)
    summary = summarise(rows)
    os.makedirs(args.out_dir, exist_ok=True)
    with open(os.path.join(args.out_dir, "results.json"), "w", encoding="utf-8") as f:
        json.dump({"benchmark": data.get("name"), "version": data.get("version"),
                   "python": platform.python_version(), "summary": summary,
                   "cases": rows}, f, indent=2, ensure_ascii=False)
    md = to_markdown(data, rows, summary)
    with open(os.path.join(args.out_dir, "results.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
