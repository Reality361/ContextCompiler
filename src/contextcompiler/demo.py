"""A small offline example distributed with the package."""

from pathlib import Path
from tempfile import TemporaryDirectory

from .pipeline import analyze, compile_bundle
from .tokens import tokenizer

PROJECT = {
    "AGENTS.md": "# Project rules\nKeep authorization checks on every invoice endpoint.\n",
    "billing/__init__.py": '"""Billing package."""\n',
    "billing/api.py": 'from .policy import can_read\n\n\ndef invoice_endpoint(user, invoice):\n'
                      '    if not can_read(user, invoice):\n        raise PermissionError\n'
                      '    return invoice["total"]\n',
    "billing/policy.py": 'def can_read(user, invoice):\n    return user == invoice["owner"]\n',
    "tests/test_api.py": "from billing.api import invoice_endpoint\n\n\n"
                         "def test_invoice_endpoint():\n"
                         '    assert invoice_endpoint("A", {"owner": "A", "total": 12}) == 12\n',
    "docs/troubleshooting.md": "# Investigating billing failures\n"
                               "Check the HTTP handler and invoice ownership before adjusting a test.\n",
    "pyproject.toml": '[project]\nname = "demo-billing"\nversion = "0.1.0"\n',
}


def demo(output: Path) -> dict:
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        for name, text in PROJECT.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode())
        task = "Investigate failing invoice endpoint test"
        counter = tokenizer()
        ir = analyze(root, task, counter, trusted=["AGENTS.md"])
        return compile_bundle(ir, task, counter, output, budget=1200)
