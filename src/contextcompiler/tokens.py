"""Local accounting with an estimate or an explicitly selected tokenizer."""

from dataclasses import dataclass
from importlib.metadata import version
from math import ceil
from typing import Callable

from .ir import ContextError


@dataclass(frozen=True, slots=True)
class Tokenizer:
    id: str
    exact: bool
    count: Callable[[str], int]


def tokenizer(name: str = "utf8-estimate", *, strict: bool = False) -> Tokenizer:
    if name == "utf8-estimate":
        if strict:
            raise ContextError("Strict budget mode requires --tokenizer tiktoken:<encoding>")
        return Tokenizer(name, False, lambda text: ceil(len(text.encode("utf-8")) / 4))
    if not name.startswith("tiktoken:"):
        raise ContextError(f"Unknown tokenizer: {name}")
    _, encoding, *recorded = name.split(":")
    if len(recorded) > 1 or not encoding:
        raise ContextError(f"Invalid tokenizer identity: {name}")
    try:
        import tiktoken
        # Construct the encoding from a checked local vocabulary.
        from .token_cache import local_encoding
        enc = local_encoding(tiktoken, encoding)
    except ImportError as exc:
        raise ContextError("Install contextcompiler[tokens] to use tiktoken") from exc
    except (ValueError, OSError, KeyError) as exc:
        raise ContextError(f"Cannot load local tokenizer {encoding}: {exc}") from exc
    return Tokenizer(f"tiktoken:{encoding}:{version('tiktoken')}", True,
                     lambda value: len(enc.encode_ordinary(value)))
