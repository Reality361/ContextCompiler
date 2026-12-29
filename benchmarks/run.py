"""Evaluate deterministic context selection against labeled evidence."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter
import tracemalloc

from contextcompiler.analysis import utility
from contextcompiler.bundle import emit, event
from contextcompiler.ir import BudgetError, VERSION, digest, json_text
from contextcompiler.pipeline import analyze
from contextcompiler.select import select
from contextcompiler.tokens import tokenizer

ROOT = Path(__file__).resolve().parents[1]


def evaluate(task: dict, condition: str) -> tuple[dict, list[dict], dict]:
    counter = tokenizer()
    tracemalloc.start()
    start = perf_counter()
    ir = analyze(ROOT / "examples" / "billing", task["task"], counter, trusted=["AGENTS.md"])
    by_id = {u.id: u for u in ir.units}
    required = {u.id for u in ir.units if [u.path, u.symbol] in task["required"]}
    if len(required) != len(task["required"]):
        raise ValueError(f"Missing or duplicate benchmark labels for {task['id']}")
    mandatory = {u.id for u in ir.units if u.mandatory}
    unit_text = emit(ir.units, "markdown")
    count = lambda units: counter.count(emit(units, "markdown"))
    budget = task["budget"]
    status = "failed"
    kept = set()
    text = ""
    dedup = 0
    explicit_budget_error = False
    try:
        if condition == "full":
            if counter.count(unit_text) <= budget:
                kept = set(by_id)
                text = unit_text
            else:
                status = "skipped"
        elif condition == "truncate":
            # Preserve UTF-8 validity while modeling a raw prefix budget.
            prefix = unit_text.encode("utf-8")[:budget * 4]
            text = prefix.decode("utf-8", errors="ignore")
            for i, u in enumerate(ir.units, 1):
                if text.startswith(emit(ir.units[:i], "markdown")):
                    kept.add(u.id)
        elif condition == "lexical":
            ranked = sorted(ir.units, key=lambda u: (not u.mandatory, -utility(u), u.path, u.start))
            for u in ranked:
                if count([x for x in ir.units if x.id in kept | {u.id}]) <= budget:
                    kept.add(u.id)
            text = emit([u for u in ir.units if u.id in kept], "markdown")
        else:
            result = select(ir, count, budget)
            kept = {u.id for u in result.units}
            dedup = sum(target in kept for target in result.aliases.values())
            kept.update(alias for alias, target in result.aliases.items() if target in kept)
            text = emit(result.units, "markdown")
    except BudgetError:
        status = "blocked"
        explicit_budget_error = True
    elapsed = (perf_counter() - start) * 1000
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    edges = [(u.id, e.target) for u in ir.units if u.id in kept for e in u.dependencies
             if e.required and e.target is not None]
    coverage = sum(target in kept for _, target in edges) / len(edges) if edges else None
    compliant = counter.count(text) <= budget if text else None
    recall = len(kept & required) / len(required)
    if status == "failed" and recall == 1 and coverage in {None, 1} and mandatory <= kept and compliant:
        status = "passed"
    missing = [f"{by_id[i].path}:{by_id[i].symbol}" for i in sorted(required - kept)]
    relevant = {u.id for u in ir.units if utility(u) > 0}
    metrics = {"input_tokens": counter.count(unit_text), "emitted_tokens": counter.count(text),
               "budget": budget, "budget_compliant": compliant, "mandatory_retained": mandatory <= kept,
               "required_recall": recall, "dependency_coverage": coverage,
               "lexical_candidate_recall": len(relevant & kept) / len(relevant) if relevant else None,
               "duplicates_avoided": dedup, "missing_required": missing,
               "explicit_budget_error": explicit_budget_error}
    run = digest(json_text([task, condition, metrics]))
    row = {"schema_version": VERSION, "run_id": run, "case_id": task["id"], "condition_id": condition,
           "status": status, "metrics": metrics, "artifacts": {}, "trace_path": None}
    events = [event(run, "evaluation.completed", {"status": status})]
    return row, events, {"run_id": run, "elapsed_ms": round(elapsed, 3), "peak_python_bytes": peak}


def main() -> None:
    cli = argparse.ArgumentParser()
    cli.add_argument("--output", type=Path, default=ROOT / "out" / "benchmark")
    args = cli.parse_args()
    cases = json.loads((ROOT / "benchmarks" / "cases.json").read_text(encoding="utf-8"))
    rows, trace, timings = [], [], []
    for case in cases:
        for condition in ("full", "truncate", "lexical", "dependency"):
            row, events, timing = evaluate(case, condition)
            rows.append(row)
            trace.extend(events)
            timings.append(timing)
    args.output.mkdir(parents=True, exist_ok=True)
    for name, text in {
        "results.json": json_text(rows),
        "timings.json": json_text(timings),
        "trace.jsonl": "".join(json.dumps(e, sort_keys=True) + "\n" for e in trace),
    }.items():
        (args.output / name).write_bytes(text.encode())
    print("Condition   Pass  Fail  Blocked  Skipped  Mean required recall (emitting runs)")
    for condition in ("full", "truncate", "lexical", "dependency"):
        group = [r for r in rows if r["condition_id"] == condition]
        emitted = [r["metrics"]["required_recall"] for r in group if r["metrics"]["emitted_tokens"]]
        statuses = [sum(r["status"] == status for r in group)
                    for status in ("passed", "failed", "blocked", "skipped")]
        average = sum(emitted) / len(emitted) if emitted else 0
        print(f"{condition:11} " + " ".join(f"{s:5}" for s in statuses) + f"  {average:6.1%}")


if __name__ == "__main__":
    main()
