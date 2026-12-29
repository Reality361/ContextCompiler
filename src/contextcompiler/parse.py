"""Parse Python, Markdown and structured documents without executing input."""

from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import PurePosixPath
import re
import tomllib

import yaml

from .ir import IR, Unit
from .sources import Input, source_lines
from .tokens import Tokenizer

HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.+?)\s*#*\s*$")
FENCE = re.compile(r"^ {0,3}([~]{3,}|\x60{3,})(.*)$")
LINK = re.compile(r"(?<!!)\[[^\]\n]+\]\(\s*(?:<([^>\n]+)>|([^)\s]+))")
MARKDOWN = {".md", ".markdown"}


@dataclass(frozen=True, slots=True)
class Reference:
    name: str
    kind: str
    origin: str = "parsed"
    required: bool = True


def markdown_sections(lines: list[str]) -> list[tuple[int, str]]:
    sections = [(0, "preamble")]
    fence = None
    front = bool(lines and lines[0].strip() == "---")
    for i, line in enumerate(lines):
        if front:
            if i > 0 and line.strip() in {"---", "..."}:
                front = False
            continue
        mark = FENCE.match(line)
        if mark:
            delimiter = mark[1]
            if fence is None:
                fence = delimiter
            elif delimiter[0] == fence[0] and len(delimiter) >= len(fence) and not mark[2].strip():
                fence = None
            continue
        if fence is None and (heading := HEADING.match(line)):
            slug = re.sub(r"[^\w -]", "", heading[1].lower()).strip().replace(" ", "-")
            section = (i, "#" + slug)
            if i == 0:
                sections[0] = section
            else:
                sections.append(section)
    return sections


def markdown_refs(text: str) -> list[Reference]:
    out = []
    fence = None
    for line in text.splitlines():
        mark = FENCE.match(line)
        if mark:
            delimiter = mark[1]
            if fence is None:
                fence = delimiter
            elif delimiter[0] == fence[0] and len(delimiter) >= len(fence) and not mark[2].strip():
                fence = None
            continue
        if fence is None:
            out.extend(Reference(a or b, "link", required=False) for a, b in LINK.findall(line))
    return out


def python_refs(nodes: list[ast.AST]) -> list[Reference]:
    found = set()
    for base in nodes:
        for node in ast.walk(base):
            if isinstance(node, ast.Import):
                found.update(Reference(a.name, "import") for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                name = "." * node.level + (node.module or "")
                for alias in node.names:
                    found.add(Reference(name.rstrip(".") + "." + alias.name
                                        if node.module else name + alias.name, "from"))
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                found.add(Reference(node.id, "symbol", "inferred", False))
    return sorted(found, key=lambda ref: (ref.kind, ref.name))


def parse(
    inputs: list[Input], diagnostics: list[dict[str, str]], counter: Tokenizer,
    trusted_paths: set[str],
) -> tuple[IR, dict[str, list[Reference]]]:
    units = []
    refs = {}
    diagnostics = list(diagnostics)
    for entry in inputs:
        src, text = entry.source, entry.text
        lines = source_lines(text)
        suffix = PurePosixPath(src.path).suffix.lower()
        spans: list[tuple[str, int, int, list[Reference]]] = []
        if suffix in {".py", ".pyi"}:
            try:
                tree = ast.parse(text, filename=src.path)
            except (SyntaxError, RecursionError):
                diagnostics.append({"path": src.path, "reason": "python_parse_fallback"})
            else:
                definitions = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
                declarations = []
                for node in tree.body:
                    if isinstance(node, definitions):
                        start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
                        declarations.append((start, node.end_lineno or node.lineno, node))
                prev = 1
                module_number = 0
                module_nodes = [n for n in tree.body if not isinstance(n, definitions)]
                for start, end, node in declarations:
                    if prev < start:
                        module_number += 1
                        segment = [n for n in module_nodes if prev <= n.lineno < start]
                        spans.append((f"module:{module_number}", prev, start - 1, python_refs(segment)))
                    spans.append((f"{'class' if isinstance(node, ast.ClassDef) else 'function'}:{node.name}",
                                  start, end, python_refs([node])))
                    prev = end + 1
                if prev <= src.lines:
                    segment = [n for n in module_nodes if prev <= n.lineno]
                    spans.append((f"module:{module_number + 1}", prev, src.lines, python_refs(segment)))
        elif suffix in MARKDOWN:
            if src.kind == "rules" or src.path in trusted_paths:
                sections = [(0, "instructions")]
            else:
                sections = markdown_sections(lines)
            for j, (start, label) in enumerate(sections):
                end = sections[j + 1][0] if j + 1 < len(sections) else src.lines
                spans.append((label, start + 1, end, markdown_refs("".join(lines[start:end]))))
            if src.kind == "skill":
                try:
                    if not lines or lines[0].strip() != "---":
                        raise ValueError
                    boundary = next(i for i, line in enumerate(lines[1:], 1) if line.strip() == "---")
                    metadata = yaml.safe_load("".join(lines[1:boundary]))
                    if not isinstance(metadata, dict) or not all(
                        isinstance(metadata.get(key), str) and metadata[key].strip()
                        for key in ("name", "description")
                    ):
                        raise ValueError
                except (StopIteration, ValueError, yaml.YAMLError, RecursionError):
                    diagnostics.append({"path": src.path, "reason": "invalid_skill_metadata"})
        elif suffix in {".json", ".toml", ".yaml", ".yml"}:
            try:
                loader = {".json": json.loads, ".toml": tomllib.loads,
                          ".yaml": yaml.safe_load, ".yml": yaml.safe_load}[suffix]
                value = loader(text)
                references = []
                # Explicit references are supported only for opt-in handoff files.
                if src.kind == "handoff" and isinstance(value, dict) and "context_dependencies" in value:
                    declared = value["context_dependencies"]
                    if not isinstance(declared, list) or not all(isinstance(v, str) for v in declared):
                        raise ValueError
                    references = [Reference(v, "link", "declared") for v in declared]
                spans.append(("document", 1, src.lines, references))
            except (ValueError, yaml.YAMLError, RecursionError):
                diagnostics.append({"path": src.path, "reason": "configuration_parse_fallback"})
        if not spans:
            spans = [("document", 1, src.lines, [])]
        seen: Counter[str] = Counter()
        for symbol, start, end, references in spans:
            content = "".join(lines[start - 1:end])
            duplicate = seen[symbol]
            seen[symbol] += 1
            label = f"{symbol}-{duplicate}" if duplicate else symbol
            if not content.strip() and src.kind not in {"rules", "skill"}:
                continue
            trusted = src.path in trusted_paths
            unit = Unit.from_source(src, label, start, end, content,
                                    counter.count(content), counter.id,
                                    trust="project" if trusted else "untrusted")
            unit.mandatory = trusted
            units.append(unit)
            refs[unit.id] = references
    ir = IR([i.source for i in inputs], units, diagnostics)
    ir.validate()
    return ir, refs
