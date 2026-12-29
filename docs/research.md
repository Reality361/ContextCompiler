# Related work and design decisions

Repository descriptions and SPDX license identifiers were checked against public GitHub project metadata. The Agent Skills specification was also retrieved from agentskills.io. Raw GitHub README requests timed out during the check, so upstream feature comparisons are scoped to accessible metadata, the skill specification, and the installed tokenizer implementation.

| Project | Verified upstream scope | License | ContextCompiler decision |
| --- | --- | --- | --- |
| [Repomix](https://github.com/yamadashy/repomix) | Packs a repository into an AI-friendly file | MIT | Use addressable source units and apply task, closure, and budget constraints before packing. |
| [Tree-sitter](https://github.com/tree-sitter/tree-sitter) | Incremental parsing system for programming tools | MIT | Start with Python's AST. A language adapter could supply parsed spans and references from Tree-sitter. |
| [LLMLingua](https://github.com/microsoft/LLMLingua) | Compresses prompts and KV cache for LLM inference | MIT | Keep the original selected slices and report omissions. Model-assisted compression would need separate evaluation. |
| [tiktoken](https://github.com/openai/tiktoken) | Byte-pair encoding tokenizer | MIT | Support an explicitly supplied local cl100k_base asset and record the installed tokenizer version. |
| [Agent Skills](https://agentskills.io/specification) | Defines SKILL.md front matter and conventions for supporting resources | Apache-2.0 for the specification repository | Recognize skill metadata and local references. Preserve an independently usable Agent Skill and leave skill routing to SkillRouter. |

Each source unit has a stable address, scope and provenance, following the separation of representation and transformations in compiler IRs. SSA and compiler correctness proofs do not carry over to agent context selection. [LLVM Language Reference](https://llvm.org/docs/LangRef.html)

Lexical BM25 gives an offline score whose term matches can be inspected. Semantic retrieval adds model and embedding dependencies and requires a separate comparison set. The implementation exposes lexical components and weights in the IR. [Robertson and Zaragoza, The Probabilistic Relevance Framework](https://doi.org/10.1561/1500000019)

A visited-set graph walk supports recursive closure, shared dependency cost, and cycles. Greedy ordering keeps the code and runtime predictable within the configured input bounds. Additive knapsack is useful when candidates are independent and have fixed costs. Graph closure and serialized token accounting make the current selection problem different. [Optimization details](architecture.md)

The source map keeps source identities, ranges, byte hashes and transformations. It records the inputs behind a context package and what changed during compaction. A hash supports integrity checks. It does not attest to authorship. [W3C PROV overview](https://www.w3.org/TR/prov-overview/)
