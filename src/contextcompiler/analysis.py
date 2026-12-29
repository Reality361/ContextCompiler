"""Resolve local dependency candidates and score lexical task relevance."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable
import math
from pathlib import PurePosixPath
import posixpath
import re
from urllib.parse import unquote, urlsplit

from .ir import ContextError, Edge, IR, Unit
from .parse import Reference

TERM = re.compile(r"[^\W_]+", re.UNICODE)


def words(text: str) -> list[str]:
    split = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text)
    return TERM.findall(split.casefold())


def link_units(unit: Unit, reference: str, paths: dict[str, list[Unit]]) -> list[Unit]:
    try:
        value = urlsplit(reference)
    except ValueError:
        return []
    if value.scheme or value.netloc or value.path.startswith("/"):
        return []
    path = posixpath.normpath(posixpath.join(posixpath.dirname(unit.path), unquote(value.path)))
    if not value.path:
        path = unit.path
    targets = paths.get(path, [])
    if value.fragment:
        return [t for t in targets if t.symbol == "#" + unquote(value.fragment).lower()]
    return targets


def resolve(ir: IR, refs: dict[str, list[Reference]], *, mandatory_paths: Iterable[str] = (),
            skill_paths: Iterable[str] = ()) -> None:
    paths: dict[str, list[Unit]] = defaultdict(list)
    symbols: dict[tuple[str, str], list[Unit]] = defaultdict(list)
    modules: dict[str, list[str]] = defaultdict(list)
    for unit in ir.units:
        paths[unit.path].append(unit)
        if unit.symbol.startswith(("function:", "class:")):
            symbols[(unit.path, unit.symbol.split(":", 1)[1])].append(unit)
    for path in paths:
        if not path.endswith((".py", ".pyi")):
            continue
        parts = list(PurePosixPath(path).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        if parts:
            modules[".".join(parts)].append(path)
            if parts[0] == "src" and len(parts) > 1:
                modules[".".join(parts[1:])].append(path)

    mandatory = set(mandatory_paths) | set(skill_paths)
    if unknown := mandatory - paths.keys():
        raise ContextError("Mandatory source missing: " + ", ".join(sorted(unknown)))
    trusted_rules = [u for u in ir.units if u.kind == "rules" and u.trust == "project"]
    for unit in ir.units:
        if unit.path in mandatory:
            unit.mandatory = True
        edges = set()
        for ref in refs.get(unit.id, []):
            targets: list[Unit] = []
            if ref.kind == "symbol":
                targets = symbols.get((unit.path, ref.name), [])
            elif ref.kind == "link":
                if not ref.required and ("://" in ref.name or ref.name.startswith("mailto:")):
                    continue
                targets = link_units(unit, ref.name, paths)
            else:
                name = ref.name
                relative = name.startswith(".")
                if relative:
                    level = len(name) - len(name.lstrip("."))
                    package = list(PurePosixPath(unit.path).parts[:-1])
                    if package and package[0] == "src":
                        package.pop(0)
                    base = package[:len(package) - level + 1] if level <= len(package) else []
                    name = ".".join([*base, name.lstrip(".")]).strip(".")
                candidates = modules.get(name, [])
                if ref.kind == "from" and not candidates:
                    module, _, symbol = name.rpartition(".")
                    candidates = modules.get(module, [])
                    if len(candidates) == 1:
                        target_path = candidates[0]
                        targets = symbols.get((target_path, symbol), []) or paths[target_path]
                if not targets and len(candidates) == 1:
                    targets = paths[candidates[0]]
                if not targets and not relative and not candidates:
                    # External imports are optional evidence, while local ambiguities are reported.
                    edges.add(Edge(ref.name, None, "parsed", False))
                    continue
            if targets:
                edges.update(Edge(ref.name, t.id, ref.origin, ref.required)
                             for t in targets if t.id != unit.id)
            elif ref.kind != "symbol":
                edges.add(Edge(ref.name, None, ref.origin, ref.required))
        # Retain module context around selected Python definitions. Import statements
        # inherit their resolved cross-file dependencies through these module units.
        if unit.symbol.startswith(("function:", "class:")):
            edges.update(Edge(t.symbol, t.id, "inferred") for t in paths[unit.path]
                         if t.symbol.startswith("module:"))
        for target in trusted_rules:
            if target.id == unit.id:
                continue
            parent = posixpath.dirname(target.path)
            if not parent or unit.path.startswith(parent + "/"):
                edges.add(Edge(target.path, target.id, "declared"))
        unit.dependencies = sorted(edges, key=lambda e: (e.reference, e.target or "", e.origin, e.required))
    ir.validate()


def score(ir: IR, task: str, *, changed: Iterable[str] = ()) -> None:
    query = set(words(task))
    external = set(changed)
    counts = [Counter(words(unit.content)) for unit in ir.units]
    frequencies = Counter(word for doc in counts for word in doc.keys() & query)
    average = sum(sum(d.values()) for d in counts) / max(1, len(counts)) or 1.0
    for unit, doc in zip(ir.units, counts, strict=True):
        length = sum(doc.values())
        bm25 = 0.0
        for term in sorted(query & doc.keys()):
            df = frequencies[term]
            idf = math.log1p((len(counts) - df + 0.5) / (df + 0.5))
            freq = doc[term]
            bm25 += idf * freq * 2.2 / (freq + 1.2 * (0.25 + 0.75 * length / average))
        unit.features = {
            "bm25": bm25,
            "path": float(len(query.intersection(words(unit.path)))),
            "symbol": float(len(query.intersection(words(unit.symbol)))),
            "changed": float(unit.path in external),
        }


def utility(unit: Unit) -> float:
    f = unit.features
    return (f.get("bm25", 0) + 1.5 * f.get("path", 0) + 2 * f.get("symbol", 0)
            + f.get("changed", 0) + unit.priority)
