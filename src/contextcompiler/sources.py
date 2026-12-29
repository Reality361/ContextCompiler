"""Bounded local source discovery, exclusion and UTF-8 decoding."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import os
from pathlib import Path
import re
import stat

from pathspec import GitIgnoreSpec

from .ir import ContextError, Source, digest, relative_path

LANGUAGES = {
    ".py": "code", ".pyi": "code", ".md": "reference", ".markdown": "reference",
    ".txt": "reference", ".rst": "reference", ".json": "configuration",
    ".yaml": "configuration", ".yml": "configuration", ".toml": "configuration",
    ".ini": "configuration", ".cfg": "configuration",
    ".sh": "code", ".ps1": "code", ".js": "code", ".ts": "code",
}
HARD_DIRS = frozenset({
    ".git", ".hg", ".svn", ".venv", "venv", "node_modules", "__pycache__", "dist",
    "build", "out", "vendor", ".tox", ".pytest_cache", ".mypy_cache", ".ssh", ".aws",
    ".gnupg", ".agentbridge",
})
SECRET_NAMES = re.compile(
    r"(^\.env(?:\.|$)|^\.?(?:credentials|secrets|auth|tokens?|service[-_]account|private[-_]config)"
    r"(?:[._-]|$)|^id_(?:rsa|ed25519|ecdsa|dsa)|\.(?:key|pem|pfx|p12|kdbx)$)", re.I,
)
SECRET_CONTENT = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:ghp_[A-Za-z0-9]{30,}|"
    r"github_pat_[A-Za-z0-9_]{30,}|AKIA[A-Z0-9]{16}|sk-(?:proj-)?[A-Za-z0-9_-]{24,})\b"
    r"|(?im:^\s*[\x22\x27]?(?:password|api[_-]?key|client[_-]?secret|access[_-]?token)"
    r"[\x22\x27]?\s*[:=]\s*[\x22\x27][^\x22\x27\r\n]{8,}[\x22\x27])"
)
RULE_FILES = frozenset({"AGENTS.md", "CLAUDE.md"})


@dataclass(frozen=True, slots=True)
class Input:
    source: Source
    text: str


def is_link(path: Path) -> bool:
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def safe_path(root: Path, name: str) -> Path:
    relative_path(name)
    path = root
    for piece in name.split("/"):
        path /= piece
        if is_link(path):
            raise ContextError(f"Symlink or reparse point refused: {name}")
    if not path.resolve().is_relative_to(root.resolve()):
        raise ContextError(f"Path escapes the input root: {name}")
    return path


def source_lines(text: str) -> list[str]:
    return [m[0] for m in re.finditer(r"[^\r\n]+(?:\r\n|\r|\n)?|\r\n|\r|\n", text)]


def bounded_read(path: Path, limit: int) -> bytes:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or is_link(path):
        raise ContextError("Expected a regular non-linked file")
    if info.st_size > limit:
        raise ContextError("File exceeds the configured byte limit")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) |
                 getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as stream:
        after = os.fstat(stream.fileno())
        if not stat.S_ISREG(after.st_mode) or not os.path.samestat(info, after):
            raise ContextError("File changed during discovery")
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ContextError("File exceeds the configured byte limit")
    return data


def discover(
    root: Path, *, paths: Iterable[str] = (), excludes: Iterable[str] = (),
    trusted: Iterable[str] = (), handoffs: Iterable[str] = (), max_file_bytes: int = 262144,
    max_files: int = 2000, max_total_bytes: int = 16 * 1024 * 1024,
) -> tuple[list[Input], list[dict[str, str]]]:
    root = root.absolute()
    if not root.is_dir() or is_link(root):
        raise ContextError("Expected a local, non-linked input directory")
    root = root.resolve()
    if min(max_file_bytes, max_files, max_total_bytes) < 1:
        raise ContextError("Input limits must be positive")
    requested = tuple(paths)
    trusted_paths = set(trusted)
    handoff_paths = set(handoffs)
    for name in (*requested, *trusted_paths, *handoff_paths):
        safe_path(root, name)
    extra = GitIgnoreSpec.from_lines(excludes)
    inputs: list[Input] = []
    skipped: list[dict[str, str]] = []
    total = 0
    seen = 0

    def note(path: str, reason: str) -> None:
        skipped.append({"path": path, "reason": reason})

    def visit(folder: Path, inherited: tuple[tuple[Path, GitIgnoreSpec], ...]) -> None:
        nonlocal total, seen
        rules = inherited
        ignore = folder / ".gitignore"
        if ignore.exists() and not is_link(ignore):
            rules += ((folder, GitIgnoreSpec.from_lines(
                bounded_read(ignore, max_file_bytes).decode("utf-8-sig").splitlines())),)
        for entry in sorted(folder.iterdir(), key=lambda p: p.name):
            name = entry.relative_to(root).as_posix()
            if requested and not any(
                name == p or name.startswith(p + "/") or p.startswith(name + "/")
                for p in requested
            ):
                continue
            if entry.name == ".gitignore":
                continue
            seen += 1
            if seen > max_files:
                raise ContextError("Input entry limit reached. Narrow the source paths.")
            if is_link(entry):
                note(name, "symlink_or_reparse_point")
                continue
            directory = entry.is_dir()
            if (directory and entry.name.lower() in HARD_DIRS) or SECRET_NAMES.search(entry.name):
                note(name, "default_sensitive_or_generated_exclusion")
                continue
            ignored = False
            suffix = "/" if directory else ""
            for base, rule in rules:
                status = rule.check_file(entry.relative_to(base).as_posix() + suffix)
                if status.include is not None:
                    ignored = status.include
            if ignored or extra.match_file(name + suffix):
                note(name, "ignored")
                continue
            if directory:
                if len(entry.relative_to(root).parts) >= 64:
                    raise ContextError("Input directory depth limit reached")
                visit(entry, rules)
                continue
            kind = LANGUAGES.get(entry.suffix.lower())
            if entry.name in RULE_FILES:
                kind = "rules"
            elif entry.name == "SKILL.md":
                kind = "skill"
            elif entry.name == "HANDOFF.md" or name in handoff_paths:
                kind = "handoff"
            if kind is None:
                note(name, "unsupported_extension")
                continue
            try:
                data = bounded_read(entry, max_file_bytes)
            except (OSError, ContextError):
                note(name, "unreadable_or_oversize")
                continue
            total += len(data)
            if total > max_total_bytes:
                raise ContextError("Aggregate input byte limit reached")
            try:
                if b"\x00" in data:
                    note(name, "binary")
                    continue
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                note(name, "unsupported_encoding")
                continue
            if SECRET_CONTENT.search(text):
                note(name, "potential_secret")
                continue
            source = Source(name, kind, digest(data), "utf-8-sig" if data.startswith(b"\xef\xbb\xbf")
                            else "utf-8", max(1, len(source_lines(text))))
            inputs.append(Input(source, text))

    visit(root, ())
    available = {entry.source.path for entry in inputs}
    missing = (trusted_paths | handoff_paths) - available
    if missing:
        raise ContextError("Explicit source was excluded or unavailable: " + ", ".join(sorted(missing)))
    return sorted(inputs, key=lambda i: i.source.path), sorted(skipped, key=lambda s: s["path"])
