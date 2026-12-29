# Security

Inputs are local data. The compiler does not run source scripts or send source contents to external services. Trust labels reflect explicit approval. A downstream agent remains responsible for authorization and prompt-injection controls.

Review output bundles, file paths, analysis JSON, and traces before sharing. Secret filters are heuristic. Keep inputs stable during compilation and compile a snapshot when another process may change the tree. Artifact hashes check internal integrity and do not authenticate authorship. See [architecture](docs/architecture.md) for scope and limits.

Report sensitive findings privately through the repository owner's available GitHub security reporting channel. Use synthetic data when describing the issue and omit real secrets.
