"""Load supported tiktoken assets from an explicit local file."""

import os
from pathlib import Path

from .ir import ContextError

ENCODINGS = {
    "cl100k_base": (r"'(?i:[sdmt]|ll|ve|re)|[^\r\n\p{L}\p{N}]?+\p{L}++|\p{N}{1,3}+| ?[^\s\p{L}\p{N}]++[\r\n]*+|\s++$|\s*[\r\n]|\s+(?!\S)|\s", 100256,
                   "223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7"),
}


def local_encoding(tiktoken, encoding: str):
    from tiktoken.load import load_tiktoken_bpe

    if encoding not in ENCODINGS:
        raise ContextError("Offline tiktoken currently supports cl100k_base")
    path = os.environ.get("CONTEXTCOMPILER_CL100K_BPE")
    if not path or not Path(path).is_file():
        raise ContextError("Set CONTEXTCOMPILER_CL100K_BPE to a local cl100k_base.tiktoken file")
    pattern, first, check = ENCODINGS[encoding]
    return tiktoken.Encoding(
        encoding,
        pat_str=pattern,
        mergeable_ranks=load_tiktoken_bpe(str(Path(path).resolve()), check),
        special_tokens={"<|endoftext|>": first + 1, "<|fim_prefix|>": first + 2,
                        "<|fim_middle|>": first + 3, "<|fim_suffix|>": first + 4,
                        "<|endofprompt|>": first + 20},
    )
