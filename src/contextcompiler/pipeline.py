"""Coordinate the independently callable compilation stages."""

from pathlib import Path

from .analysis import resolve, score
from .bundle import emit, manifest, write_bundle
from .ir import CATEGORIES, ContextError, IR
from .parse import parse
from .select import select
from .sources import discover
from .tokens import Tokenizer


def analyze(root: Path, task: str, counter: Tokenizer, *, paths=(), excludes=(),
            trusted=(), mandatory=(), handoffs=(), skills=(), changed=(), priorities=None,
            max_file_bytes: int = 262144) -> IR:
    inputs, diagnostics = discover(root, paths=paths, excludes=excludes, trusted=trusted,
                                   handoffs=handoffs, max_file_bytes=max_file_bytes)
    ir, references = parse(inputs, diagnostics, counter, set(trusted))
    resolve(ir, references, mandatory_paths=mandatory, skill_paths=skills)
    for unit in ir.units:
        unit.priority = (priorities or {}).get(unit.kind, 0)
    score(ir, task, changed=changed)
    return ir


def compile_bundle(ir: IR, task: str, counter: Tokenizer, destination: Path, *,
                   budget: int, format: str = "markdown", reserve: int = 0,
                   category_caps: dict[str, int] | None = None, ranking: str = "dependency",
                   dedup: bool = True, strict: bool = False) -> dict:
    from .bundle import OUTPUTS
    caps = category_caps or {}
    if format not in OUTPUTS or any(cat not in CATEGORIES or n < 0 for cat, n in caps.items()):
        raise ContextError("Invalid format or category budget")
    if strict and not counter.exact:
        raise ContextError("Strict mode requires an exact tokenizer")
    ir.validate()
    selection = select(ir, lambda units: counter.count(emit(units, format)), budget,
                       reserve=reserve, caps=caps, ranking=ranking, dedup=dedup)
    policy = {"budget": budget, "reserve": reserve, "category_caps": caps, "format": format,
              "ranking": ranking, "deduplicate": dedup, "strict": strict}
    return write_bundle(destination, manifest(ir, selection, task, counter, policy), selection)
