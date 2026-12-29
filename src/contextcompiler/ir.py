"""Versioned intermediate representation and structural invariants."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from hashlib import sha256
import json
from pathlib import PurePosixPath, PureWindowsPath
import re

VERSION = "1.0"
CATEGORIES = frozenset({"code", "reference", "configuration", "rules", "skill", "handoff"})
TRUST = frozenset({"untrusted", "project"})
ORIGINS = frozenset({"parsed", "inferred", "declared"})
_HASH = re.compile(r"[0-9a-f]{64}")


class ContextError(ValueError):
    """Invalid input or unsatisfied constraints."""


class BudgetError(ContextError):
    """Mandatory serialized context exceeds an applicable budget."""


class DependencyError(ContextError):
    """A mandatory unit has an unresolved required dependency."""


def digest(value: str | bytes) -> str:
    return sha256(value.encode("utf-8") if isinstance(value, str) else value).hexdigest()


def json_text(value: object) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def relative_path(value: str) -> str:
    if not isinstance(value, str) or not value:
        raise ContextError("Expected a nonempty relative path")
    path = PurePosixPath(value)
    if (
        path.is_absolute()
        or path.as_posix() != value
        or PureWindowsPath(value).drive
        or any(part in {"..", "."} for part in value.split("/"))
        or any(ch in value for ch in '\\:\x00')
        or any(ord(ch) < 32 for ch in value)
    ):
        raise ContextError(f"Invalid relative path: {value!r}")
    return value


@dataclass(frozen=True, slots=True)
class Source:
    path: str
    kind: str
    hash: str
    encoding: str
    lines: int

    @property
    def id(self) -> str:
        return digest(self.path)


@dataclass(frozen=True, slots=True)
class Edge:
    reference: str
    target: str | None
    origin: str
    required: bool = True


@dataclass(frozen=True, slots=True)
class Transformation:
    name: str
    lossy: bool
    detail: str


@dataclass(slots=True)
class Unit:
    source_id: str
    path: str
    kind: str
    symbol: str
    start: int
    end: int
    content: str
    content_hash: str
    id: str
    tokens: int
    tokenizer: str
    trust: str = "untrusted"
    mandatory: bool = False
    priority: int = 0
    dependencies: list[Edge] = field(default_factory=list)
    features: dict[str, float] = field(default_factory=dict)
    transformations: list[Transformation] = field(default_factory=list)

    @staticmethod
    def identity(path: str, symbol: str) -> str:
        return digest(json_text([path, symbol]))

    @classmethod
    def from_source(
        cls, source: Source, symbol: str, start: int, end: int, content: str,
        tokens: int, tokenizer: str, *, trust: str = "untrusted",
    ) -> Unit:
        return cls(source.id, source.path, source.kind, symbol, start, end, content,
                   digest(content), cls.identity(source.path, symbol), tokens,
                   tokenizer, trust)


@dataclass(slots=True)
class IR:
    sources: list[Source]
    units: list[Unit]
    diagnostics: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict:
        self.validate()
        return {
            "schema_version": VERSION,
            "sources": [dict(asdict(s), id=s.id) for s in self.sources],
            "units": [asdict(u) for u in self.units],
            "diagnostics": self.diagnostics,
        }

    @classmethod
    def from_dict(cls, value: dict) -> IR:
        try:
            if value["schema_version"] != VERSION:
                raise ContextError("Unsupported Context IR version")
            sources = []
            for row in value["sources"]:
                fields = dict(row)
                identity = fields.pop("id")
                source = Source(**fields)
                if identity != source.id:
                    raise ContextError("Source identity mismatch")
                sources.append(source)
            units = [
                Unit(**dict(row, dependencies=[Edge(**e) for e in row["dependencies"]],
                            transformations=[Transformation(**t) for t in row["transformations"]]))
                for row in value["units"]
            ]
            ir = cls(sources, units, value["diagnostics"])
            ir.validate()
            return ir
        except (KeyError, TypeError, AttributeError) as exc:
            raise ContextError("Malformed Context IR") from exc

    def validate(self) -> None:
        sources = {s.id: s for s in self.sources}
        units = {u.id: u for u in self.units}
        if len(sources) != len(self.sources) or len(units) != len(self.units):
            raise ContextError("Duplicate source or unit identity")
        for s in self.sources:
            relative_path(s.path)
            if s.kind not in CATEGORIES or not _HASH.fullmatch(s.hash) or s.lines < 1:
                raise ContextError(f"Invalid source metadata: {s.path}")
        for u in self.units:
            s = sources.get(u.source_id)
            if not s or (s.path, s.kind) != (u.path, u.kind):
                raise ContextError(f"Invalid source identity: {u.path}")
            if not 1 <= u.start <= u.end <= s.lines:
                raise ContextError(f"Invalid source range: {u.path}")
            if u.id != Unit.identity(u.path, u.symbol) or u.content_hash != digest(u.content):
                raise ContextError(f"Unit identity or content hash mismatch: {u.path}")
            if u.tokens < 0 or not u.tokenizer or u.trust not in TRUST:
                raise ContextError(f"Invalid unit metadata: {u.path}")
            for edge in u.dependencies:
                if edge.origin not in ORIGINS or (edge.target is not None and edge.target not in units):
                    raise ContextError(f"Invalid edge: {u.path}")
