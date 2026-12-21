#!/usr/bin/env python3
"""Export Morad's Persian-English Dictionary to a native Apple Dictionary bundle.

Reads the same published web data shards (entries + lookup index) that
export_web.py produces, cleans known source-data formatting artifacts, adds
literal macOS Look Up index forms (ZWNJ, Arabic kaf/yeh, alef maqsura, ezafeh,
and plural ZWNJ forms), fixes BiDi/RTL directionality (RTL headwords and
embedded Persian runs, LTR English definitions), styles register tags as pills,
and emits Apple Dictionary Development Kit XML plus Dark-Mode-ready CSS and
plist metadata.
"""
from __future__ import annotations

import argparse
import html
import json
import plistlib
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

VERSION = "1.4.0"

XML_HEADER = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<d:dictionary xmlns="http://www.w3.org/1999/xhtml" '
    'xmlns:d="http://www.apple.com/DTDs/DictionaryService-1.0.rng">\n'
)
XML_FOOTER = "</d:dictionary>\n"

ZWNJ = "\u200c"
PERSIAN_TO_ARABIC = str.maketrans({"ی": "ي", "ک": "ك"})
DISPLAY_TRANSLATION = str.maketrans({
    "ي": "ی",
    "ى": "ی",
    "ك": "ک",
    "ۀ": "ه",
    "ة": "ه",
    "إ": "ا",
    "أ": "ا",
    "ٱ": "ا",
})
META_HEADWORDS = frozenset({
    "درباره این فرهنگ لغت",
    "مشاهده کلمات مرتبط",
})
ZWNJ_PLURAL_SUFFIXES = ("هایی", "هایم", "هایت", "هایش", "های", "ها")
TAG_PREFIX_RE = re.compile(r"^\[([^\]]+)\]\s*(.*)$", re.S)
PERSIAN_RUN_RE = re.compile(
    r"[\u0600-\u06ff\u200c\u200d]+(?:[\s\-]+[\u0600-\u06ff\u200c\u200d]+)*"
)
SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+([,.;:!?])")
DEHKHODA_META_NOTE_RE = re.compile(
    r"\s*\((?:incorrect synonym|translation error|note:)[^)]*\)",
    re.I,
)
VALID_XML_CHAR_RE = re.compile(
    r"[^\x09\x0A\x0D\x20-\uD7FF\uE000-\uFFFD\U00010000-\U0010FFFF]"
)

CSS = """body {
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif;
  direction: ltr;
  text-align: left;
  color: #172e28;
  line-height: 1.55;
  margin: 0;
  padding: 12px 24px 22px;
}
h1 {
  font-family: "Vazirmatn", "SF Arabic", "Geeza Pro", "Tahoma", -apple-system, sans-serif;
  font-size: 1.65em;
  font-weight: 700;
  line-height: 1.45;
  margin: 0 0 0.15em;
  padding: 0 2px;
  direction: rtl;
  text-align: right;
  unicode-bidi: isolate;
  color: #132c25;
}
p.pos {
  color: #5e7267;
  font-size: 0.78em;
  font-style: italic;
  margin: 0 0 0.75em;
  direction: ltr;
  text-align: left;
}
div.source {
  margin: 0.65em 0 0;
  border-top: 1px solid #dfe2da;
  padding-top: 0.45em;
  direction: ltr;
  text-align: left;
}
div.source h3 {
  margin: 0 0 0.35em;
  color: #5c7065;
  font-size: 0.70em;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  direction: ltr;
  text-align: left;
}
ol {
  margin: 0;
  padding: 0 0 0 1.35em;
  line-height: 1.62;
  direction: ltr;
  text-align: left;
}
li {
  padding: 0 0 0.32em;
  unicode-bidi: isolate;
}
span.tag {
  display: inline-block;
  background: #e9f0ea;
  color: #2b5a45;
  font-size: 0.76em;
  font-weight: 600;
  line-height: 1.45;
  padding: 0.04em 0.42em;
  margin: 0 0.35em 0 0;
  border-radius: 4px;
  vertical-align: 0.05em;
}
span.fa {
  font-family: "Vazirmatn", "SF Arabic", "Geeza Pro", "Tahoma", sans-serif;
  direction: rtl;
  unicode-bidi: isolate;
  font-size: 1.05em;
}
@media (prefers-color-scheme: dark) {
  body {
    color: #e6efe8;
  }
  h1 {
    color: #f0f6f1;
  }
  p.pos {
    color: #9db2a5;
  }
  div.source {
    border-top-color: #33453d;
  }
  div.source h3 {
    color: #9ab3a4;
  }
  span.tag {
    background: #274337;
    color: #c2e3c9;
  }
}
"""


def xml_clean(text: str) -> str:
    return VALID_XML_CHAR_RE.sub("", text)


def fold_key(text: str) -> str:
    """Fold Persian/Arabic variants, ZWNJ, and combining marks for comparison."""
    text = unicodedata.normalize("NFKC", text).translate(DISPLAY_TRANSLATION)
    text = text.replace(ZWNJ, "").replace("\u200d", "").replace("\u0640", "")
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", text).strip()


def clean_gloss(source: str, gloss: str, headword: str) -> tuple[str, bool]:
    """Clean known source-specific formatting glitches without altering meanings."""
    original = gloss
    text = xml_clean(gloss).strip()
    if source == "HMT":
        text = text.replace("never&eless", "nevertheless")
        # Strip echoed Persian headword (including tanwin/ZWNJ differences, e.g. ابدا for ابداً).
        parts = text.split(" ", 1)
        if (
            len(parts) == 2
            and re.search(r"[\u0600-\u06ff]", parts[0])
            and fold_key(parts[0]) == fold_key(headword)
        ):
            text = parts[1].strip()
        text = SPACE_BEFORE_PUNCT_RE.sub(r"\1", text)
        text = re.sub(r"\s+", " ", text).strip(" \t\r\n,;/")
    elif source == "Dehkhoda-Lexicon":
        text = DEHKHODA_META_NOTE_RE.sub("", text)
        text = re.sub(r"\s*/\s*", "; ", text)
        text = SPACE_BEFORE_PUNCT_RE.sub(r"\1", text)
        text = re.sub(r"\s+", " ", text).strip(" \t\r\n,;/")
    else:
        text = re.sub(r"\s+", " ", text).strip()
    return text, (text != original)


def render_mixed_text(text: str) -> str:
    """Escape text and isolate embedded Persian runs so BiDi order stays exact."""
    out: list[str] = []
    pos = 0
    for match in PERSIAN_RUN_RE.finditer(text):
        start, end = match.span()
        if start > pos:
            out.append(html.escape(text[pos:start], quote=False))
        run = match.group(0)
        # Only wrap runs that actually contain Persian/Arabic letters.
        if re.search(r"[\u0621-\u064a\u0671-\u06d5]", run):
            out.append(
                f'<span class="fa" dir="rtl" lang="fa">{html.escape(run, quote=False)}</span>'
            )
        else:
            out.append(html.escape(run, quote=False))
        pos = end
    if pos < len(text):
        out.append(html.escape(text[pos:], quote=False))
    return "".join(out)


def render_definition_li(text: str) -> str:
    """Render a definition line, turning leading [tag, ...] into styled pills."""
    match = TAG_PREFIX_RE.match(text)
    if match:
        tags = [t.strip() for t in match.group(1).split(",") if t.strip()]
        rest = match.group(2).strip()
        if tags and rest:
            badges = "".join(
                f'<span class="tag">{html.escape(tag, quote=False)}</span>'
                for tag in tags
            )
            return f"<li>{badges}{render_mixed_text(rest)}</li>"
    return f"<li>{render_mixed_text(text)}</li>"


def headword_lookup_variants(word: str) -> set[str]:
    """Generate literal macOS Look Up variants for a canonical headword."""
    variants = {word, fold_key(word)}
    if ZWNJ in word:
        variants.add(word.replace(ZWNJ, " "))
        variants.add(word.replace(ZWNJ, ""))
    arabic = word.translate(PERSIAN_TO_ARABIC)
    variants.add(arabic)
    if ZWNJ in arabic:
        variants.add(arabic.replace(ZWNJ, " "))
        variants.add(arabic.replace(ZWNJ, ""))
    if word.endswith("ه"):
        variants.add(word[:-1] + "ۀ")
        variants.add(word + "ٔ")
    if word.endswith("ی"):
        variants.add(word[:-1] + "ى")
    return {xml_clean(v).strip() for v in variants if v.strip()}


def alias_lookup_variants(alias: str, stem: str) -> set[str]:
    """Add literal ZWNJ forms for plural aliases so macOS Look Up matches them."""
    variants = {alias}
    if " " not in stem and " " not in alias:
        for suffix in ZWNJ_PLURAL_SUFFIXES:
            if alias == stem + suffix:
                variants.add(f"{stem}{ZWNJ}{suffix}")
                break
    return {xml_clean(v).strip() for v in variants if v.strip()}


def load_shards(shard_dir: Path) -> dict[str, dict]:
    """Merge every *.json shard in a directory into one dict."""
    merged: dict[str, dict] = {}
    for path in sorted(shard_dir.glob("*.json")):
        merged.update(json.loads(path.read_text(encoding="utf-8")))
    return merged


def build(entries_dir: Path, index_dir: Path, out: Path, version: str = VERSION) -> dict:
    entries = load_shards(entries_dir)
    index = load_shards(index_dir)

    # Filter out leaked meta/navigation entries before indexing.
    filtered_entries: dict[str, dict] = {}
    dropped_meta = 0
    for key, entry in entries.items():
        word = xml_clean(entry["word"]).strip()
        if word in META_HEADWORDS or fold_key(word) in {fold_key(m) for m in META_HEADWORDS}:
            dropped_meta += 1
            continue
        filtered_entries[key] = entry

    # Reverse index: target merge-key -> set of searchable lookup strings
    aliases_for: dict[str, set[str]] = defaultdict(set)
    for term, target in index.items():
        if target in filtered_entries:
            aliases_for[target].add(xml_clean(term).strip())

    # Reserve exact literal canonical headwords so aliases never hijack them.
    canonical_literals: dict[str, str] = {}
    for key, entry in filtered_entries.items():
        canonical_literals[entry["word"]] = key
        canonical_literals[fold_key(entry["word"])] = key

    out.mkdir(parents=True, exist_ok=True)
    xml_path = out / "Morads-Dictionary.xml"
    total_d_values = 0
    cleaned_hmt = 0
    cleaned_dehkhoda = 0
    entries_written = 0

    with xml_path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(XML_HEADER)
        for key, entry in sorted(filtered_entries.items()):
            word = xml_clean(entry["word"]).strip()
            pos = entry.get("pos", [])
            sources = entry.get("sources", {})

            # Clean glosses before emitting so empty entries are never written.
            rendered_sources: list[tuple[str, list[str]]] = []
            for source in ("Wiktionary", "Editorial", "HMT", "Dehkhoda-Lexicon"):
                raw_defs = sources.get(source)
                if not raw_defs:
                    continue
                clean_defs: list[str] = []
                seen_cf: set[str] = set()
                for d in raw_defs:
                    cleaned, changed = clean_gloss(source, d, word)
                    if changed:
                        if source == "HMT":
                            cleaned_hmt += 1
                        elif source == "Dehkhoda-Lexicon":
                            cleaned_dehkhoda += 1
                    if cleaned and cleaned.casefold() not in seen_cf:
                        seen_cf.add(cleaned.casefold())
                        clean_defs.append(cleaned)
                if clean_defs:
                    rendered_sources.append((source, clean_defs))

            if not rendered_sources:
                continue

            entries_written += 1
            stem = fold_key(word)
            d_values: set[str] = set()

            # Literal canonical headword + macOS Look Up variants (ZWNJ, Arabic, ezafeh).
            for variant in headword_lookup_variants(word):
                owner = canonical_literals.get(variant)
                if owner is None or owner == key:
                    d_values.add(variant)
            d_values.add(word)

            # All web index aliases + ZWNJ plural forms.
            for alias in aliases_for.get(key, set()):
                for variant in alias_lookup_variants(alias, stem):
                    owner = canonical_literals.get(variant)
                    if owner is None or owner == key:
                        d_values.add(variant)

            eword = html.escape(word, quote=True)
            f.write(f'<d:entry id="pde_{entries_written:06d}" d:title="{eword}">')
            # Emit primary headword index first, then sorted remaining variants.
            f.write(f'<d:index d:value="{eword}"/>')
            total_d_values += 1
            for val in sorted(d_values):
                if val == word:
                    continue
                f.write(f'<d:index d:value="{html.escape(val, quote=True)}"/>')
                total_d_values += 1

            f.write(f"<h1>{eword}</h1>")
            if pos:
                pos_text = " · ".join(sorted(pos))
                f.write(f'<p class="pos">{html.escape(pos_text, quote=False)}</p>')
            for source, defs in rendered_sources:
                f.write(f'<div class="source"><h3>{html.escape(source, quote=False)}</h3><ol>')
                for d in defs:
                    f.write(render_definition_li(d))
                f.write("</ol></div>")
            f.write("</d:entry>\n")
        f.write(XML_FOOTER)

    meta = {
        "CFBundleDevelopmentRegion": "fa",
        "CFBundleIdentifier": "org.morads.dictionary.persian-english",
        "CFBundleName": "Morad's Persian-English Dictionary",
        "CFBundleShortVersionString": version,
        "DCSDictionaryCopyright": (
            "Data: HMT (MIT), Wiktionary/Kaikki (CC BY-SA 4.0 / GFDL), "
            "Dehkhoda-Lexicon by Maani (CC BY-SA 4.0). Compiled by Morad."
        ),
        "DCSDictionaryManufacturerName": "Morad",
        "DCSDictionaryUseSystemAppearance": True,
    }
    with (out / "Morads.plist").open("wb") as f:
        plistlib.dump(meta, f, fmt=plistlib.FMT_XML)
    (out / "Morads.css").write_text(CSS, encoding="utf-8")

    stats = {
        "entries": entries_written,
        "dropped_meta_entries": dropped_meta,
        "lookup_terms_from_web": len(index),
        "indexed_d_values": total_d_values,
        "cleaned_hmt_glosses": cleaned_hmt,
        "cleaned_dehkhoda_glosses": cleaned_dehkhoda,
        "version": version,
    }
    (out / "statistics.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entries", type=Path, required=True, help="dir of entries/*.json shards")
    parser.add_argument("--index", type=Path, required=True, help="dir of index/*.json shards")
    parser.add_argument("--out", type=Path, default=Path("build/ddksrc"))
    parser.add_argument("--version", default=VERSION)
    args = parser.parse_args()
    stats = build(args.entries, args.index, args.out, args.version)
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
