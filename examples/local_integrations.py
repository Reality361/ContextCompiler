"""Smoke test against local AgentBridge, SkillRouter and SkillContract checkouts."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from contextcompiler.bundle import read_json
from contextcompiler.integrations import routed_skills, skillcontract_checks
from contextcompiler.pipeline import analyze, compile_bundle
from contextcompiler.tokens import tokenizer


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("siblings", type=Path)
    args = parser.parse_args()
    siblings = args.siblings.resolve()
    sys.path[:0] = [str(siblings / "AgentBridge"), str(siblings / "SkillContract" / "src")]
    from skillcontract.contract import Contract
    from skillcontract.runner import run

    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        task = "Git handoff context"
        counter = tokenizer()
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        bridge = subprocess.run(
            [sys.executable, "-m", "agentbridge", "handoff", "--target", "codex", "--apply"],
            cwd=root, capture_output=True, check=True,
            env=dict(os.environ, PYTHONPATH=str(siblings / "AgentBridge")),
        )
        assert (root / "HANDOFF.md").is_file(), bridge.stderr
        report = root / "route.json"
        router = subprocess.run(
            [sys.executable, "-m", "skillrouter", "route", "search code and documentation",
             "--budget", "3000", "--json"],
            cwd=siblings / "SkillRouter", capture_output=True, check=True,
        )
        report.write_bytes(router.stdout)
        ids = read_json(report)["selected"]
        assert ids, "The installed SkillRouter catalog returned no selected skills"
        for name in ids:
            skill = root / "skills" / name
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_bytes(
                f"---\nname: {name}\ndescription: Synthetic smoke-test skill\n---\n\n# Instructions\n"
                "Use local sources.\n".encode("utf-8"))
        skill_paths = routed_skills(report, root, "skills")
        ir = analyze(root, task, counter, skills=skill_paths, mandatory=["HANDOFF.md"])
        assert any(u.kind == "handoff" and u.trust == "untrusted" for u in ir.units)
        bundle = root / "bundle"
        compile_bundle(ir, task, counter, bundle, budget=8000)
        contract = Contract(
            skill="context-compilation", preconditions=(), invariants=(),
            postconditions=("contextcompiler-verify",),
        )
        checks = skillcontract_checks(root)
        valid = run(contract, {"bundle": "bundle"}, checks=checks, execute=lambda _: None)
        invalid = run(contract, {"bundle": "missing"}, checks=checks, execute=lambda _: None)
        assert valid.status == "passed" and invalid.status == "failed"
        print(f"Verified AgentBridge HANDOFF.md, {len(ids)} SkillRouter selections, "
              "and SkillContract passing and failing checks.")


if __name__ == "__main__":
    main()
