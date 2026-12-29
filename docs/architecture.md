# Architecture and trade-offs

    Source discovery -> Parsing -> Context IR -> Static analysis
        -> Deduplication and selection -> Emission -> Independent bundle verification

ContextCompiler applies a compiler-style pipeline to context preparation. It preserves selected payload text and records selection decisions. Omission can change what a downstream model understands. There is no semantic-equivalence guarantee.

## Sources and analysis

Discovery walks an explicitly chosen root, applies nested .gitignore rules and caller exclusions, and bounds entry count, depth, file bytes and aggregate source bytes. It skips links and Windows reparse points, binary data, unsupported encodings, common secret paths and recognizable secret patterns. Analysis inputs use UTF-8 with an optional BOM. Source hashes cover original bytes. Unit hashes cover the exact decoded slice, including line endings. Run against a stable checkout. Best-effort filesystem checks cannot eliminate every race against a process modifying ancestors during discovery.

Python AST emits top-level function and class units plus intervening module ranges. Classes retain method bodies. Source slices include decorators. Local import resolution recognizes conventional package paths and src layouts. Module ranges carry imports required by selected definitions. Same-file name matches are optional inferred edges. Runtime imports, environment-specific sys.path, and full symbol binding are outside the analysis. Markdown uses ATX headings and fenced blocks, with basic inline link detection and optional path or anchor edges. Setext headings, reference-style links and renderer-specific anchor disambiguation are outside the initial subset. Text and unsupported source languages with known extensions remain whole files. JSON, TOML and YAML use established parsers and retain original text. Invalid supported syntax falls back to whole-file text with a diagnostic. YAML uses safe_load. There is no script execution.

Project rules are identified by filename and receive project authority and mandatory status only with explicit approval. Required references can be declared in caller-designated structured handoffs via context_dependencies. A Skill's SKILL.md front matter is checked for name and description, and links can point to local reference and script units. Scripts remain data. Lexical ranking combines BM25, symbol and path overlap, a Git status feature, and caller category priorities. Scores are utilities. Source order is stable, and the manifest exposes feature values and decisions. Enable the Git status feature only for trusted checkouts. It invokes the installed Git command against the repository and disables filesystem monitors and submodule inspection.

## Optimization and budget

Exact deduplication applies to nonmandatory reference units with equal hashes, trust labels, and dependency lists. The manifest records the original unit, representative and whether the representative was selected. Selected units keep complete content. Relevance filtering and budget omissions reduce coverage. Exact deduplication can be disabled with --no-dedup.

All compilation rankings seed mandatory roots and their required closure. The dependency strategy also expands resolved optional edges and sorts candidates by utility divided by initially unselected closure cost. The ratio strategy uses root token cost, and relevance uses raw utility. Candidate acceptance always checks required closure and remeasures the serialized result. Walking a closure uses a visited set, so cycles terminate and shared dependencies are charged once. The heuristic can miss a better feasible combination. Dynamic programming is an option for small additive independent cases. Shared graph costs and tokenizer behavior across unit boundaries make that assumption unsuitable for the default.

For V units, E edges and B bytes of serialized data, a closure probe costs O(V + E) in the worst case. V candidate probes and trial serialization yield O(V(V + E + B)) worst-case work for selection when using the byte estimate, plus sorting. Exact tokenization adds its encoding cost for each trial. Category caps measure the sum of raw unit counts for each category. The total budget includes final serialized metadata and the caller's overhead reserve. Sidecar files are excluded from the payload budget. A strict count is exact for the selected local tokenizer and version. Provider prompt framing, usage and system messages can add cost.

## Limits and next steps

A dependency may be parsed, inferred, or declared. Unknown absolute Python imports are treated as external or unresolved evidence. Mandatory unresolved required edges fail compilation. Statically detected dependencies and file exclusions are incomplete. Trust labels and fenced content help consumers handle untrusted data. Consumers decide which material may influence actions. Consider package-aware name binding, incremental graph construction, and a bounded lookahead ranking that can reconsider earlier picks.
