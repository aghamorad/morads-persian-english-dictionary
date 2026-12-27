#!/usr/bin/env python3
"""Produce a tiny disposable bilingual dictionary and unrelated route for Chromium QA."""
from pathlib import Path
import sys
import json

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from export_web import export_site
from export_thesaurus import export_thesaurus
from make_source import get_entry, add_definition

if __name__ == '__main__':
    root = Path(sys.argv[1]).resolve()
    root.mkdir(parents=True, exist_ok=False)
    entries = {}
    for word, gloss in [('کتاب', 'book'), ('خانه', 'house')]:
        add_definition(get_entry(entries, word, 'Wiktionary'), 'Wiktionary', gloss)
    out = root / 'dict'
    export_site(entries, out, REPO / 'web', REPO / 'web/benign-monster-octopus.png')
    source = root / 'moby.txt'
    source.write_text('alpha,beta,gamma\nbeta,alpha,gamma\n', encoding='utf-8')
    export_thesaurus(source, out)
    (root / 'other.json').write_text('{"unrelated":true}', encoding='utf-8')

    if '--pack-bench' in sys.argv[2:]:
        # Pure invented payloads for pack throughput; not part of real indexes.
        for i in range(256):
            (out / 'data/entries' / f'qa{i}.json').write_text(
                json.dumps({'i': i, 'text': 'نمونه ' * 4000}, ensure_ascii=False),
                encoding='utf-8')
