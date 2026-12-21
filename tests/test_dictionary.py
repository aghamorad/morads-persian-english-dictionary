"""Offline regression tests for lexical quality, browser export, and Apple Dictionary export."""

import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from export_apple import build as build_apple, clean_gloss, render_definition_li
from export_web import export_site, shard_name
from make_source import (
    add_definition, get_entry, hmt_plain_text, kindle_entry, load_editorial,
    load_kaikki, merge_key,
)


class DictionaryTests(unittest.TestCase):
    def test_persian_script_normalization(self):
        self.assertEqual(merge_key("كتاب"), merge_key("کتاب"))
        self.assertEqual(merge_key("خانهٔ"), merge_key("خانۀ"))
        self.assertEqual(merge_key("کتاب‌ها"), merge_key("کتابها"))

    def test_editorial_idioms_and_register(self):
        entries = {}
        load_editorial(Path(__file__).resolve().parents[1] / "lexicon/idioms.json", entries)
        self.assertGreaterEqual(len(entries), 60)
        slang = entries[merge_key("چس‌ناله")]
        self.assertTrue(any("vulgar" in text for text in slang.definitions["Editorial"]))
        proverb = entries[merge_key("نان به نرخ روز خوردن")]
        self.assertIn("نون به نرخ روز خوردن", proverb.forms)
        self.assertTrue(any("opportun" in text for text in proverb.definitions["Editorial"]))

    def test_wiktionary_labels_preserve_senses(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "kaikki.jsonl"
            path.write_text(json.dumps({
                "word": "فرضی", "pos": "adj",
                "senses": [
                    {"glosses": ["imaginary"], "tags": ["literary"]},
                    {"glosses": ["hypothetical"], "tags": ["formal"]},
                ],
            }, ensure_ascii=False) + "\n", encoding="utf-8")
            entries = {}
            load_kaikki(path, entries)
            senses = entries[merge_key("فرضی")].definitions["Wiktionary"]
            self.assertIn("[literary] imaginary", senses)
            self.assertIn("[formal] hypothetical", senses)

    def test_web_export_variants_and_filtered_owners(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            web = root / "web"
            web.mkdir()
            (web / "index.html").write_text("test", encoding="utf-8")
            cover = root / "cover.png"
            cover.write_bytes(b"test")
            entries = {}
            book = get_entry(entries, "کتاب", "Wiktionary")
            add_definition(book, "Wiktionary", "book")
            # A headword without definitions must not steal an inflection alias.
            get_entry(entries, "کتابی", "HMT")
            result = export_site(entries, root / "site", web, cover)
            self.assertEqual(result["entries"], 1)
            index = json.loads((root / "site/data/index" / (shard_name("ک") + ".json")).read_text(encoding="utf-8"))
            self.assertEqual(index["کتابی"], merge_key("کتاب"))
            self.assertEqual(index["کتاب"], merge_key("کتاب"))
            entry = json.loads((root / "site/data/entries" / (shard_name("ک") + ".json")).read_text(encoding="utf-8"))
            self.assertEqual(entry[merge_key("کتاب")]["sources"]["Wiktionary"], ["book"])

    def test_kindle_html_escaping(self):
        entries = {}
        entry = get_entry(entries, "نمونه", "Wiktionary")
        add_definition(entry, "Wiktionary", 'example & <script>alert("x")</script>')
        markup = kindle_entry(1, entry, [])
        self.assertNotIn("<script>", markup)
        self.assertIn("&lt;script&gt;", markup)

    def test_hmt_cleaning_echo_punct_and_corruption(self):
        cleaned = hmt_plain_text("ابدا nowise , nothing , never&eless", "ابداً")
        self.assertEqual(cleaned, "nowise, nothing, nevertheless")
        gloss, changed = clean_gloss("Dehkhoda-Lexicon", "retribution / revenge (incorrect synonym, should be خسارت)", "تقاص")
        self.assertTrue(changed)
        self.assertEqual(gloss, "retribution; revenge")

    def test_render_definition_li_tags_and_bidi_span(self):
        li = render_definition_li("[archaic, literary] present stem form of آمدن (âmadan)")
        self.assertIn('<span class="tag">archaic</span>', li)
        self.assertIn('<span class="tag">literary</span>', li)
        self.assertIn('<span class="fa" dir="rtl" lang="fa">آمدن</span>', li)

    def test_export_apple_bidi_dark_mode_meta_drop_and_literal_indexes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            entries_dir = root / "entries"
            index_dir = root / "index"
            entries_dir.mkdir()
            index_dir.mkdir()
            entries = {
                "کتاب": {"word": "کتاب", "pos": ["noun"], "sources": {"Wiktionary": ["[formal] book"], "HMT": ["volume , tome"]}},
                "خانه": {"word": "خانه", "pos": ["noun"], "sources": {"HMT": ["house"]}},
                "ابدا": {"word": "ابداً", "pos": ["adv"], "sources": {"HMT": ["ابدا never&eless , never"]}},
                "درباره این فرهنگ لغت": {"word": "درباره این فرهنگ لغت", "pos": [], "sources": {"HMT": ["About this Glossary"]}},
            }
            index = {
                "کتاب": "کتاب",
                "کتابها": "کتاب",
                "کتابهایی": "کتاب",
                "خانه": "خانه",
                "خانه ای": "خانه",
                "ابدا": "ابدا",
                "درباره این فرهنگ لغت": "درباره این فرهنگ لغت",
            }
            (entries_dir / "0600.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
            (index_dir / "0600.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")

            stats = build_apple(entries_dir, index_dir, root / "out", version="1.4.0")
            self.assertEqual(stats["entries"], 3)
            self.assertEqual(stats["dropped_meta_entries"], 1)

            xml = (root / "out/Morads-Dictionary.xml").read_text(encoding="utf-8")
            ET.parse(root / "out/Morads-Dictionary.xml")
            # Meta entry must be absent
            self.assertNotIn("درباره این فرهنگ لغت", xml)
            # HMT cleaning must apply
            self.assertIn("volume, tome", xml)
            self.assertIn("nevertheless, never", xml)
            self.assertNotIn("never&amp;eless", xml)
            # Register tag pill
            self.assertIn('<span class="tag">formal</span>', xml)
            # Literal macOS Look Up indexes for ZWNJ, Arabic kaf/yeh, ezafeh, and tanwin
            for expected in ("کتاب", "كتاب", "کتابها", "کتاب‌ها", "کتابهایی", "کتاب‌هایی", "خانه ای", "خانۀ", "خانهٔ", "ابداً", "ابدا"):
                self.assertIn(f'd:value="{expected}"', xml)

            css = (root / "out/Morads.css").read_text(encoding="utf-8")
            self.assertIn("prefers-color-scheme: dark", css)
            self.assertIn("direction: ltr;", css)
            self.assertIn("direction: rtl;", css)

    def test_export_apple_nim_faseleh_hamza_kasreh_and_zero_dups(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            entries_dir = root / "entries"
            index_dir = root / "index"
            entries_dir.mkdir()
            index_dir.mkdir()
            entries = {
                "کتاب": {"word": "کتاب", "pos": ["noun"], "sources": {"Wiktionary": ["book"]}},
                "خانه": {"word": "خانه", "pos": ["noun"], "sources": {"Wiktionary": ["house"]}},
                "آن": {"word": "آن", "pos": ["pron"], "sources": {"Wiktionary": ["that"]}},
                "آنها": {"word": "آنها", "pos": ["pron"], "sources": {"Wiktionary": ["they"]}},
                "وطن": {"word": "وطن", "pos": ["noun"], "sources": {"Wiktionary": ["homeland"]}},
                "هموطن": {"word": "هموطن", "pos": ["noun"], "sources": {"Wiktionary": ["compatriot"]}},
                "مسئله": {"word": "مسئله", "pos": ["noun"], "sources": {"Wiktionary": ["problem"]}},
                "هیئت": {"word": "هیئت", "pos": ["noun"], "sources": {"Wiktionary": ["board"]}},
                "آبانبار": {"word": "آب‌انبار", "pos": ["noun"], "sources": {"Wiktionary": ["cistern"]}},
                "آب‌ انبار": {"word": "آب‌ انبار", "pos": ["noun"], "sources": {"HMT": ["water tank"]}},
                "جمعالجمع": {"word": "جمع‌‌الجمع", "pos": ["noun"], "sources": {"HMT": ["double plural"]}},
                "رگه": {"word": "رگه‌", "pos": ["noun"], "sources": {"HMT": ["vein"]}},
            }
            index = {k: k for k in entries}
            index["کتابها"] = "کتاب"
            index["خانه ای"] = "خانه"
            index["خانه ی"] = "خانه"
            (entries_dir / "0600.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
            (index_dir / "0600.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")

            stats = build_apple(entries_dir, index_dir, root / "out", version="1.4.1")
            # آب‌ انبار collapses cleanly into آب‌انبار
            self.assertEqual(stats["entries"], 11)
            xml = (root / "out/Morads-Dictionary.xml").read_text(encoding="utf-8")
            ET.parse(root / "out/Morads-Dictionary.xml")
            # Bad ZWNJ cleaned in titles and index values (no trailing/leading/double/space-adjacent ZWNJ)
            import re
            d_vals = re.findall(r'<d:index d:value="([^"]*)"/>', xml)
            titles = re.findall(r'<d:entry id="[^"]+" d:title="([^"]*)">', xml)
            for val in titles + d_vals:
                self.assertFalse(
                    val.startswith("\u200c") or val.endswith("\u200c") or "\u200c\u200c" in val or " \u200c" in val or "\u200c " in val,
                    f"Bad ZWNJ in {val!r}",
                )
            # Every critical nim-faseleh, hamza, colloquial -هات, prefix, and kasreh variant exists
            for expected in (
                "خانه‌ای", "خانه ای", "خانه‌ی", "خانه ی", "خانۀ", "خانهٔ",
                "کتاب‌هات", "کتابهات", "کتاب هات", "کتابِ",
                "آن‌ها", "آنها", "آن ها",
                "هم‌وطن", "هموطن", "هم وطن",
                "مسئله", "مسأله", "مسألة", "هیئت", "هیأت",
                "جمع‌الجمع", "رگه",
            ):
                self.assertIn(f'd:value="{expected}"', xml, f"Missing index: {expected!r}")
            # Zero duplicate d:index values across entries
            self.assertEqual(len(d_vals), len(set(d_vals)))


if __name__ == "__main__":
    unittest.main()
