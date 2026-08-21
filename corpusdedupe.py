'''Shingle primitives for corpus deduplication.'''

import hashlib
import re
from typing import Sequence

TOKEN_RE = re.compile(r'[a-z0-9]+')


def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


def shingle_hashes(tokens: Sequence[str], size: int) -> frozenset[int]:
    if size < 1:
        raise ValueError('shingle size must be positive')
    if not tokens:
        return frozenset()
    if len(tokens) <= size:
        chunks = [tuple(tokens)]
    else:
        chunks = [tuple(tokens[i : i + size]) for i in range(len(tokens) - size + 1)]
    return frozenset(
        int.from_bytes(
            hashlib.blake2b(' '.join(chunk).encode('utf-8'), digest_size=8).digest(),
            'big',
        )
        for chunk in chunks
    )


def jaccard(left: frozenset[int], right: frozenset[int]) -> float:
    if not left and not right:
        return 1.0
    union = left | right
    if not union:
        return 0.0
    return len(left & right) / len(union)


def split_paragraphs(text: str) -> list[str]:
    normalized = text.replace('\r\n', '\n').replace('\r', '\n')
    blocks = re.split(r'\n\s*\n', normalized.strip())
    return [block.strip() for block in blocks if block.strip()]
