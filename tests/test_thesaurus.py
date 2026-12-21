#!/usr/bin/env python3
"""Unit tests for export_thesaurus.py."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from export_thesaurus import export_thesaurus, parse_moby


class ThesaurusExportTests(unittest.TestCase):
    def test_merges_senses_links_homographs_and_cleans_self_refs(self) -> None:
        sample = "\n".join([
            "alpha,beta,Beta,alpha,gamma,Alpha",
            "lady,woman,Lady,dame",
            "Lady,noblewoman,lady",
            "cackle,laugh,giggle",
            "cackle,cluck,gabble",
            "123,number,count",
        ]) + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "mthesaur.txt"
            src.write_text(sample, encoding="utf-8")
            shards, headwords, stats = parse_moby(src)

            self.assertEqual(stats["source_records"], 6)
            self.assertEqual(stats["entries"], 5)
            self.assertEqual(stats["merged_duplicates"], 1)
            self.assertEqual(headwords, ["123", "alpha", "cackle", "lady"])

            alpha = shards["a"]["alpha"][0]
            self.assertEqual(alpha["s"], [["beta", "gamma"]])
            self.assertNotIn("h", alpha)

            ladies = shards["l"]["lady"]
            self.assertEqual([x["w"] for x in ladies], ["Lady", "lady"])
            self.assertEqual(ladies[0]["h"], ["lady"])
            self.assertEqual(ladies[1]["h"], ["Lady"])

            cackle = shards["c"]["cackle"][0]
            self.assertEqual(cackle["s"], [["giggle", "laugh"], ["cluck", "gabble"]])

            self.assertIn("123", shards["_"])

            out = Path(tmp) / "site"
            manifest = export_thesaurus(src, out)
            self.assertTrue((out / "data/thesaurus/manifest.json").is_file())
            self.assertTrue((out / "data/thesaurus/headwords.json").is_file())
            loaded = json.loads((out / "data/thesaurus/c.json").read_text(encoding="utf-8"))
            self.assertEqual(loaded["cackle"][0]["w"], "cackle")
            self.assertEqual(manifest["entries"], 5)


if __name__ == "__main__":
    unittest.main()
