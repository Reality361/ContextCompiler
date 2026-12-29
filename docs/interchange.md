# Interchange formats

Schemas use JSON Schema Draft 2020-12. The Context IR, manifest, selected units, omission report, trace event and evaluation result use schema_version "1.0". Producers should update the schema version when changing the wire contract. Readers should reject an unsupported version and preserve the original file for diagnosis. The Python loader checks identity, hash, range and graph invariants. The structural JSON schemas are also validated in the test suite.

## Context IR

The IR has sources, units and diagnostics. A source stores its relative POSIX path, kind, raw byte hash, encoding and line count. The source ID is SHA-256 of its relative path. A unit ID is SHA-256 of the canonical JSON pair of path and symbol. Edits inside a stable named unit preserve its ID and change its content hash. Renaming a path or symbol changes the ID. Repeated definitions and headings use occurrence suffixes. Synthetic module range IDs can shift after structural edits.

A unit has a 1-based inclusive line range, complete decoded content, content hash, raw token count and tokenizer identity. It also carries priority, mandatory status, trust, relevance features, dependencies and transformation history. A dependency stores the original reference, nullable resolved target, origin and required flag. A source or unit hash is an identity or integrity mechanism. External authentication and source access remain caller responsibilities.

## Bundles and traces

Each bundle contains manifest.json, units.json, omissions.json, and one context.md, context.txt or context.json artifact. The manifest records task and run identifiers, sources, source map entries, final accounting, policy, mandatory/selected/omitted IDs, hashes and verification findings. The task identifier hashes task text. The run identifier hashes canonical decision metadata excluding the run ID and artifact digests. Identical inputs and policies produce identical bundle bytes. The trace is separate, because event timestamps vary.

The verifier checks artifact paths and hashes, source map consistency, duplicate representatives, selected unit hashes, required closure, mandatory units, category caps and the exact emitted serialization. The omission report also lists files skipped in discovery and parser diagnostics. Verification without the original project establishes internal consistency. It cannot establish the origin of omitted material.

Optional compile tracing writes the shared event envelope as JSON Lines. The benchmark emits evaluation-result rows, timings and a trace. These formats describe the local tools' interchange and can be consumed independently.

## Optional local integrations

- AgentBridge emits HANDOFF.md. Compile that document as handoff context and use a task that targets the relevant heading or note. Git-state verification stays with AgentBridge.
- SkillRouter exposes selected IDs through route --json. Pass the report with --skill-route and the relative catalog directory with --skill-root. The compiler includes the mapped SKILL.md units as mandatory and can follow their local links. The router owns ranking and capability decisions.
- SkillContract runner.run accepts a mapping of named Python checks. Pass skillcontract_checks(workspace) from contextcompiler.integrations and supply the bundle's relative path as context["bundle"]. Reference contextcompiler-verify in the contract.
- The trace and evaluation envelopes are available for other tooling to consume. SkillTrace and AgentBenchKit consumers are future integration work. Markdown, text, and JSON are portable payloads. Install the optional Agent Skill according to the host's documented skill loading mechanism.
