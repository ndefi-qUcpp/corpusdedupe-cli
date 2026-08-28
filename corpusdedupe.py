'''Near-duplicate paragraph detection for text corpora.'''

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

TOKEN_RE = re.compile(r'[a-z0-9]+')
TEXT_SUFFIXES = {'.txt', '.md', '.rst'}


@dataclass(frozen=True)
class Paragraph:
    source: str
    ordinal: int
    text: str
    shingles: frozenset[int]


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


def iter_documents(root: Path) -> Iterable[tuple[str, str]]:
    for path in sorted(root.rglob('*')):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        yield path.relative_to(root).as_posix(), path.read_text(encoding='utf-8', errors='replace')


class DedupeStore:
    def __init__(self, path: Path) -> None:
        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute(
            '''
            CREATE TABLE IF NOT EXISTS paragraphs (
                id INTEGER PRIMARY KEY,
                source TEXT NOT NULL,
                ordinal INTEGER NOT NULL,
                text TEXT NOT NULL,
                shingles TEXT NOT NULL
            )
            '''
        )
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()

    def add(self, paragraph: Paragraph) -> int:
        cursor = self.connection.execute(
            'INSERT INTO paragraphs(source, ordinal, text, shingles) VALUES (?, ?, ?, ?)',
            (
                paragraph.source,
                paragraph.ordinal,
                paragraph.text,
                json.dumps(sorted(paragraph.shingles)),
            ),
        )
        self.connection.commit()
        return int(cursor.lastrowid)

    def nearest(self, shingles: frozenset[int], threshold: float) -> tuple[int, float] | None:
        best: tuple[int, float] | None = None
        for row in self.connection.execute('SELECT id, shingles FROM paragraphs ORDER BY id'):
            other = frozenset(json.loads(row['shingles']))
            score = jaccard(shingles, other)
            if score < threshold:
                continue
            if best is None or score > best[1]:
                best = (int(row['id']), score)
        return best


def process_corpus(root: Path, store: DedupeStore, shingle_size: int, threshold: float) -> dict:
    scanned = 0
    kept = 0
    duplicates: list[dict] = []
    for source, text in iter_documents(root):
        for ordinal, block in enumerate(split_paragraphs(text), start=1):
            tokens = tokenize(block)
            if not tokens:
                continue
            shingles = shingle_hashes(tokens, shingle_size)
            scanned += 1
            match = store.nearest(shingles, threshold)
            if match is not None:
                match_id, score = match
                duplicates.append(
                    {
                        'source': source,
                        'ordinal': ordinal,
                        'duplicate_of': match_id,
                        'similarity': round(score, 4),
                    }
                )
                continue
            store.add(Paragraph(source, ordinal, block, shingles))
            kept += 1
    return {
        'scanned': scanned,
        'kept': kept,
        'duplicates': duplicates,
        'shingle': shingle_size,
        'threshold': threshold,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='corpusdedupe',
        description='Remove near-duplicate paragraphs from a text corpus.',
    )
    parser.add_argument('corpus', type=Path, help='directory containing text files')
    parser.add_argument('--shingle', type=int, default=5, help='tokens per shingle (default: 5)')
    parser.add_argument(
        '--threshold',
        type=float,
        default=0.9,
        help='Jaccard similarity required for a duplicate (default: 0.9)',
    )
    parser.add_argument(
        '--db',
        type=Path,
        default=Path('.corpusdedupe.sqlite'),
        help='SQLite database path (default: .corpusdedupe.sqlite)',
    )
    parser.add_argument('--json', action='store_true', help='print the report as JSON')
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.corpus.is_dir():
        parser.error('corpus must be a directory')
    if args.shingle < 1:
        parser.error('--shingle must be at least 1')
    if not 0.0 < args.threshold <= 1.0:
        parser.error('--threshold must be greater than 0 and at most 1')
    store = DedupeStore(args.db)
    try:
        report = process_corpus(args.corpus, store, args.shingle, args.threshold)
    finally:
        store.close()
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        scanned = report['scanned']
        kept = report['kept']
        count = len(report['duplicates'])
        print(f'scanned={scanned} kept={kept} duplicates={count}')
        for item in report['duplicates']:
            print(
                'duplicate {source}#{ordinal} of id={duplicate_of} '
                'similarity={similarity}'.format(**item)
            )
    return 0


if __name__ == '__main__':
    sys.exit(main())
