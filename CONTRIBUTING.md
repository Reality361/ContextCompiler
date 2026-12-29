# Contributing

Use Python 3.11 or newer. Install the editable package with the dev extra. Run the unit suite and the local benchmark from the repository root.

    python -m pip install -e ".[dev]"
    python -m unittest discover -s tests -v
    python benchmarks/run.py

Document changes to selection policies and report benchmark regressions by case. Use synthetic fixtures for security and trust tests. Run the commands in [publication](docs/publication.md) to review the staged files before publishing.
