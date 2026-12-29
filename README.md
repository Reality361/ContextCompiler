# ContextCompiler

ContextCompiler turns local project files into a versioned, task-relevant context bundle for an AI agent. It parses and maps source units, scores them against a task, and fits complete units and their dependencies into a measured output budget. The default pipeline runs offline without an LLM.

## Start on Windows PowerShell

    Set-Location C:\GitHub\ContextCompiler
    python -m pip install -e ".[dev]"
    contextcompiler doctor
    contextcompiler demo --output out/demo-local
    contextcompiler analyze examples/billing --task "Investigate invoice ownership" --trust AGENTS.md
    contextcompiler compile examples/billing --task "Investigate invoice ownership" --trust AGENTS.md --budget 450 --reserve 25 --output out/billing
    contextcompiler verify out/billing
    contextcompiler explain out/billing/manifest.json

Choose a new output directory on each compile. The bundle contains the primary Markdown, text, or JSON payload, plus portable units, a manifest with source maps, and an omission report. Use compare to review the differences between two verified bundles. The default accounting unit is an estimate derived from UTF-8 bytes.

For exact local counts under tiktoken's cl100k_base encoding, install the tokens extra, obtain the public vocabulary separately, and point the compiler to the local copy.

    python -m pip install -e ".[dev,tokens]"
    New-Item -ItemType Directory -Path out -Force | Out-Null
    curl.exe -fL https://openaipublic.blob.core.windows.net/encodings/cl100k_base.tiktoken -o out/cl100k_base.tiktoken
    $env:CONTEXTCOMPILER_CL100K_BPE = (Resolve-Path out/cl100k_base.tiktoken).Path
    contextcompiler compile examples/billing --task "Investigate invoice ownership" --trust AGENTS.md --budget 450 --tokenizer tiktoken:cl100k_base --strict --output out/billing-strict
    contextcompiler verify out/billing-strict

Exit codes are 0 for success, 2 for invalid input or I/O, 3 for an impossible budget, and 4 for an unsatisfied mandatory dependency. Only explicitly approved files receive the project trust label. Use --mandatory when a file must be present but should keep its default trust label. Read [security](SECURITY.md) before sharing a bundle.

- [Architecture, parsers and limits](docs/architecture.md)
- [Context IR, bundle formats and integrations](docs/interchange.md)
- [Local evaluation](docs/evaluation.md)
- [Related work and design decisions](docs/research.md)
- [Batched GitHub publication](docs/publication.md)
- [Current handoff](HANDOFF.md)
