"""Validate the published schemas against actual compiler output."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from jsonschema import Draft202012Validator, FormatChecker
import yaml

from contextcompiler.bundle import event, read_json
from contextcompiler.demo import demo
from contextcompiler.pipeline import analyze
from contextcompiler.tokens import tokenizer

ROOT = Path(__file__).resolve().parents[1]


class InterchangeTests(unittest.TestCase):
    def validate(self, name, value):
        schema = read_json(ROOT / "schemas" / f"{name}.schema.json")
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema, format_checker=FormatChecker()).validate(value)

    def test_ir_and_bundle_schemas(self):
        ir = analyze(ROOT / "examples" / "billing", "invoice", tokenizer(), trusted=["AGENTS.md"])
        self.validate("context-ir", ir.to_dict())
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "bundle"
            result = demo(root)
            for name, artifact in (("manifest", "manifest.json"), ("context", "units.json"),
                                   ("omissions", "omissions.json")):
                self.validate(name, read_json(root / artifact))
            self.validate("trace-event", event(result["run_id"], "test.checked", result))

    def test_evaluation_schemas_and_repeatability(self):
        import sys

        with tempfile.TemporaryDirectory() as td:
            a, b = (Path(td) / name for name in ("a", "b"))
            for out in (a, b):
                run = subprocess.run([sys.executable, "benchmarks/run.py", "--output", str(out)],
                                     cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual((a / "results.json").read_bytes(), (b / "results.json").read_bytes())
            for row in json.loads((a / "results.json").read_bytes()):
                self.validate("evaluation-result", row)
            for line in (a / "trace.jsonl").read_text(encoding="utf-8").splitlines():
                self.validate("trace-event", json.loads(line))

    def test_agent_skill_metadata(self):
        path = ROOT / "skills" / "context-compilation" / "SKILL.md"
        lines = path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], "---")
        metadata = yaml.safe_load("\n".join(lines[1:lines.index("---", 1)]))
        self.assertEqual(metadata["name"], path.parent.name)
        self.assertRegex(metadata["name"], r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
        self.assertTrue(0 < len(metadata["description"]) <= 1024)

    @unittest.skipUnless(os.name == "nt", "Windows junction check")
    def test_windows_junction_is_skipped(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            inside = base / "input"
            elsewhere = base / "external"
            inside.mkdir()
            elsewhere.mkdir()
            (elsewhere / "file.md").write_text("External", encoding="utf-8")
            link = inside / "junction"
            result = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(elsewhere)],
                                    capture_output=True)
            if result.returncode:
                self.skipTest("This Windows environment cannot create a junction")
            try:
                ir = analyze(inside, "external", tokenizer())
                self.assertEqual(ir.sources, [])
                self.assertEqual(ir.diagnostics, [
                    {"path": "junction", "reason": "symlink_or_reparse_point"}])
            finally:
                link.rmdir()
