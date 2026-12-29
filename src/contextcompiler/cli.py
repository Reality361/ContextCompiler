"""Command-line interface for inspecting, compiling and verifying context."""

from __future__ import annotations

import argparse
from importlib.metadata import version
from pathlib import Path
import sys

from . import __version__
from .bundle import event, read_json, verify
from .demo import demo
from .integrations import changed_paths, routed_skills
from .ir import BudgetError, CATEGORIES, ContextError, DependencyError, json_text
from .pipeline import analyze, compile_bundle
from .tokens import tokenizer


def allocations(values: list[str], *, signed: bool = False) -> dict[str, int]:
    result = {}
    for entry in values:
        key, sep, number = entry.partition("=")
        if not sep or key not in CATEGORIES or key in result:
            raise ContextError(f"Invalid category allocation: {entry}")
        value = int(number)
        if not signed and value < 0:
            raise ContextError(f"Negative category cap: {entry}")
        result[key] = value
    return result


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="contextcompiler")
    root.add_argument("--version", action="version", version=__version__)
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor")
    for name in ("inspect", "analyze", "compile"):
        cmd = commands.add_parser(name)
        cmd.add_argument("root", type=Path)
        cmd.add_argument("--path", action="append", default=[])
        cmd.add_argument("--exclude", action="append", default=[])
        cmd.add_argument("--trust", action="append", default=[], help="Approve a project source")
        cmd.add_argument("--mandatory", action="append", default=[])
        cmd.add_argument("--handoff", action="append", default=[])
        cmd.add_argument("--git-changes", action="store_true")
        cmd.add_argument("--priority", action="append", default=[], metavar="CATEGORY=POINTS")
        cmd.add_argument("--skill-route", type=Path)
        cmd.add_argument("--skill-root", default=".agents/skills")
        cmd.add_argument("--max-file-bytes", type=int, default=262144)
        cmd.add_argument("--tokenizer", default="utf8-estimate")
        if name != "inspect":
            cmd.add_argument("--task", required=True)
        if name == "compile":
            cmd.add_argument("--budget", type=int, required=True)
            cmd.add_argument("--reserve", type=int, default=0)
            cmd.add_argument("--category-cap", action="append", default=[], metavar="CATEGORY=TOKENS")
            cmd.add_argument("--ranking", choices=["dependency", "relevance", "ratio"], default="dependency")
            cmd.add_argument("--format", choices=["markdown", "text", "json"], default="markdown")
            cmd.add_argument("--strict", action="store_true")
            cmd.add_argument("--no-dedup", action="store_true")
            cmd.add_argument("--output", type=Path, default=Path("out/context"))
            cmd.add_argument("--trace", type=Path, help="Write a new JSON Lines trace file")
    commands.add_parser("explain").add_argument("manifest", type=Path)
    commands.add_parser("verify").add_argument("bundle", type=Path)
    cmp = commands.add_parser("compare")
    cmp.add_argument("a", type=Path)
    cmp.add_argument("b", type=Path)
    commands.add_parser("demo").add_argument("--output", type=Path, default=Path("out/demo"))
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        cmd = args.command
        if cmd == "doctor":
            data = {"version": __version__, "python": sys.version.split()[0], "offline": True,
                    "dependencies": {name: version(name) for name in ("pathspec", "PyYAML")},
                    "default_tokenizer": "utf8-estimate"}
        elif cmd == "demo":
            data = demo(args.output)
        elif cmd == "verify":
            data = verify(args.bundle)
        elif cmd == "explain":
            m = read_json(args.manifest)
            data = {name: m[name] for name in ("run_id", "task_id", "tokenizer", "emitted_tokens",
                                              "policy", "source_map", "input_diagnostics")}
        elif cmd == "compare":
            a, b = (verify(folder) for folder in (args.a, args.b))
            ma, mb = (read_json(folder / "manifest.json") for folder in (args.a, args.b))
            original, revised = (set(m["selected_units"]) for m in (ma, mb))
            data = {"a": a, "b": b, "removed": sorted(original - revised),
                    "added": sorted(revised - original), "common": len(original & revised),
                    "same_tokenizer": ma["tokenizer"] == mb["tokenizer"]}
        else:
            strict = getattr(args, "strict", False)
            task = getattr(args, "task", "")
            if cmd != "inspect" and not task.strip():
                raise ContextError("Task text must be nonempty")
            counter = tokenizer(args.tokenizer, strict=strict)
            ir = analyze(args.root, task, counter, paths=args.path, excludes=args.exclude,
                         trusted=args.trust, mandatory=args.mandatory, handoffs=args.handoff,
                         skills=routed_skills(args.skill_route, args.root, args.skill_root)
                         if args.skill_route else (),
                         changed=changed_paths(args.root) if args.git_changes else (),
                         priorities=allocations(args.priority, signed=True),
                         max_file_bytes=args.max_file_bytes)
            data = ir.to_dict()
            if cmd == "compile":
                def compile_context() -> dict:
                    return compile_bundle(
                        ir, task, counter, args.output, budget=args.budget,
                        format=args.format, reserve=args.reserve,
                        category_caps=allocations(args.category_cap), ranking=args.ranking,
                        dedup=not args.no_dedup, strict=strict)

                if args.trace:
                    with args.trace.open("x", encoding="utf-8", newline="\n") as trace:
                        data = compile_context()
                        trace.write(json_text(event(data["run_id"], "compilation.verified", data))
                                    .replace("\n", "") + "\n")
                else:
                    data = compile_context()
        sys.stdout.write(json_text(data))
        return 0
    except BudgetError as exc:
        print(f"Budget violation: {exc}", file=sys.stderr)
        return 3
    except DependencyError as exc:
        print(f"Unsatisfied dependency: {exc}", file=sys.stderr)
        return 4
    except (ValueError, OSError, KeyError, RecursionError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
