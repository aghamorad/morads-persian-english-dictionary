"""Small fabricated inputs: keep collisions, normalization and shard precedence exact."""
from pathlib import Path
import tempfile
import json
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import export_apple as apple


class AppleExportShape(unittest.TestCase):
    def test_metadata_sentinel_folding_does_not_scale_with_entries(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); entries=base/'entries';index=base/'index'
            entries.mkdir(); index.mkdir()
            rows={f'word{i}': {'word':f'نو{i}ی', 'sources':{'HMT':['invented']}}
                  for i in range(90)}
            (entries/'1.json').write_text(json.dumps(rows))
            (index/'1.json').write_text('{}')
            with patch.object(apple, 'fold_key', wraps=apple.fold_key) as folding:
                self.assertEqual(apple.build(entries,index,base/'out')['entries'],90)
            counts={mark:sum(call.args==(mark,) for call in folding.call_args_list) for mark in apple.META_HEADWORDS}
            self.assertEqual(counts,dict.fromkeys(apple.META_HEADWORDS,1))

    def test_later_shard_wins_and_cleaned_collisions_remain_owned(self):
        dtag='{http://www.apple.com/DTDs/DictionaryService-1.0.rng}'
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); entries=base/'entries';index=base/'index'
            entries.mkdir(); index.mkdir()
            def item(word,definition): return {'word':word,'sources':{'Wiktionary':[definition]}}
            (entries/'a.json').write_text(json.dumps({'a':item('قدیمی','stale'),'b':item('نو','second'),'c':item('دیگر','new owner')}))
            (entries/'b.json').write_text(json.dumps({'a':item('نو\u200c','first')}))
            (index/'a.json').write_text(json.dumps({'نامک':'a','همنام':'b','دیگر':'b'}))
            (index/'b.json').write_text(json.dumps({'نامک':'c'}))
            stats=apple.build(entries,index,base/'out')
            self.assertEqual((stats['entries'], stats['lookup_terms_from_web']),(2,3))
            doc=ET.parse(base/'out/Morads-Dictionary.xml')
            nodes={e.attrib[dtag+'title']:e for e in doc.iter(dtag+'entry')}
            def aliases(word):return {e.attrib[dtag+'value'] for e in nodes[word].iter(dtag+'index')}
            self.assertEqual([x.text for x in nodes['نو'].iter('{http://www.w3.org/1999/xhtml}li')],['first','second'])
            self.assertNotIn('دیگر',aliases('نو')); self.assertIn('همنام',aliases('نو'))
            self.assertNotIn('نامک',aliases('نو')); self.assertIn('نامک',aliases('دیگر'))
