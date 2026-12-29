# Offline evaluation

Run from the repository root.

    python benchmarks/run.py
    python benchmarks/run.py --output out/benchmark-repeat
    Get-FileHash out/benchmark/results.json,out/benchmark-repeat/results.json

The input is a synthetic multi-file billing service. Eight cases cover a full fit, a small query, cross-file evidence, ambiguous names, mandatory project rules, duplicate references, an impossible budget and an untrusted ticket. Required unit labels are stored in benchmarks/cases.json and are read only by the evaluator. The four conditions are full packing when it fits, fixed-budget raw prefix truncation, lexical selection without closure, and dependency-aware compilation. Exact duplicate aliases count toward evidence retention only if the representative was emitted.

A passing run emits a budget-compliant payload, retains all independently labeled evidence and mandatory units, and preserves its known required dependencies. An explicit impossible-budget error is marked blocked. Full packing is skipped when it cannot fit. Required recall is averaged over emitting runs, which means the conditions aggregate different case sets. The machine-readable report records per-case metrics and named misses.

| Condition | Pass | Fail | Blocked | Skipped | Mean required recall on emitting runs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full context | 1 | 0 | 0 | 7 | 100.0% |
| Fixed truncation | 1 | 7 | 0 | 0 | 38.5% |
| Lexical | 4 | 4 | 0 | 0 | 72.9% |
| Dependency aware | 5 | 2 | 1 | 0 | 91.7% |

The complete Markdown fixture is 1,672 estimated tokens. The dependency-aware condition met its budget on all seven emitting cases and kept every resolved required edge in those cases. It avoided one duplicate in the redundant-document case. The impossible case returned an explicit budget error. Under the cross-file budget of 370, it emitted 368 estimated tokens and omitted the test root. Under the ambiguous-name budget of 310, it emitted 277 and omitted the production endpoint. Both cases show that closure preserves required relationships for units already chosen and that greedy ranking can still omit a labeled root.

The final Windows run measured a 22.34 ms median and a peak of 293,257 traced Python bytes for dependency-aware selection across eight cases. The redundant case emitted 124 estimated tokens with one duplicate represented by its alias.

Results are written to out/benchmark/results.json, with separate Python allocation peaks and elapsed time in timings.json. Timings include discovery, analysis and selection under tracemalloc and exclude optional tokenizer provisioning and CLI startup. Trace timestamps and timings vary independently of deterministic result rows. This synthetic evaluation measures context retention and budget decisions. A live agent was not run, and task success was not measured.
