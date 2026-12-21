#!/usr/bin/env python3
"""Export Grady Ward's public-domain Moby Thesaurus II into static PWA shards."""

from __future__ import annotations

import argparse
import collections
import json
import re
from pathlib import Path

EXPECTED_COUNT = 30260
DEFAULT_SHA256 = "7c9742b1ed94435a893c0719b426725edb8a5242f8c526a75461bd6cee2dfd32"


def clean_term(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip())


def shard_for(term: str) -> str:
    for ch in term.casefold():
        if "a" <= ch <= "z":
            return ch
    return "_"


def parse_moby(source: Path, strict: bool = False) -> tuple[dict[str, list[dict]], list[str], dict]:
    raw_bytes = source.read_bytes()
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")

    raw_by_head: dict[str, list[list[str]]] = collections.OrderedDict()
    heads_by_cf: dict[str, list[str]] = collections.defaultdict(list)
    source_records = 0
    internal_dups_removed = 0
    self_refs_removed = 0

    for lineno, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        parts = line.split(",")
        head = clean_term(parts[0])
        terms_raw = [clean_term(x) for x in parts[1:] if clean_term(x)]
        if not head or not terms_raw:
            raise ValueError(f"Malformed Moby record on line {lineno}")
        source_records += 1

        seen_cf: set[str] = set()
        terms: list[str] = []
        for term in terms_raw:
            if term == head:
                self_refs_removed += 1
                continue
            cf = term.casefold()
            if cf in seen_cf:
                internal_dups_removed += 1
                continue
            seen_cf.add(cf)
            terms.append(term)
        terms.sort(key=lambda t: (t.casefold(), t))

        if head in raw_by_head:
            raw_by_head[head].append(terms)
        else:
            raw_by_head[head] = [terms]
            heads_by_cf[head.casefold()].append(head)

    if strict and source_records != EXPECTED_COUNT:
        raise ValueError(f"Expected {EXPECTED_COUNT} Moby records, got {source_records}")

    # Drop case-only self-references when no distinct homograph exists.
    for head, clusters in raw_by_head.items():
        if len(heads_by_cf[head.casefold()]) == 1:
            hcf = head.casefold()
            cleaned_clusters = []
            for terms in clusters:
                kept = [t for t in terms if t.casefold() != hcf]
                self_refs_removed += len(terms) - len(kept)
                cleaned_clusters.append(kept)
            raw_by_head[head] = cleaned_clusters

    shards: dict[str, dict[str, list[dict]]] = collections.defaultdict(dict)
    total_terms = 0
    merged_duplicates = 0
    for head, clusters in raw_by_head.items():
        if len(clusters) > 1:
            merged_duplicates += 1
        cf = head.casefold()
        shard = shard_for(head)
        homographs = [h for h in heads_by_cf[cf] if h != head]
        item: dict = {
            "w": head,
            "s": clusters,
        }
        if homographs:
            item["h"] = homographs
        shards[shard].setdefault(cf, []).append(item)
        total_terms += sum(len(c) for c in clusters)

    # Sort homograph variants deterministically inside each casefold key.
    for bucket in shards.values():
        for cf in bucket:
            bucket[cf].sort(key=lambda item: item["w"])

    headwords = sorted(heads_by_cf.keys())
    stats = {
        "source_records": source_records,
        "entries": len(raw_by_head),
        "headword_keys": len(headwords),
        "total_terms": total_terms,
        "merged_duplicates": merged_duplicates,
        "internal_dups_removed": internal_dups_removed,
        "self_refs_removed": self_refs_removed,
        "shards": sorted(shards.keys()),
    }
    return shards, headwords, stats


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )


def export_thesaurus(source: Path, out: Path, strict: bool = False) -> dict:
    shards, headwords, stats = parse_moby(source, strict=strict)
    base = out / "data" / "thesaurus"
    for shard, items in sorted(shards.items()):
        write_json(base / f"{shard}.json", items)
    write_json(base / "headwords.json", headwords)
    manifest = {
        **stats,
        "attribution": "Moby Thesaurus II by Grady Ward (Public Domain, Project Gutenberg #3202)",
    }
    write_json(base / "manifest.json", manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Moby Thesaurus II into static PWA JSON shards.")
    parser.add_argument("--source", type=Path, required=True, help="Path to mthesaur.txt")
    parser.add_argument("--out", type=Path, default=Path("site"), help="Output web root directory")
    parser.add_argument("--strict", action="store_true", help=f"Require exact {EXPECTED_COUNT} records")
    args = parser.parse_args()
    manifest = export_thesaurus(args.source, args.out, strict=args.strict)
    print(json.dumps(manifest, ensure_ascii=False))


if __name__ == "__main__":
    main()
