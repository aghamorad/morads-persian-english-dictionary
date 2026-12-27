#!/usr/bin/env python3
"""Export Morad's Persian-English Dictionary to a native Apple Dictionary bundle.

Reads the same published web data shards (entries + lookup index) that
export_web.py produces, cleans known source-data formatting and ZWNJ hygiene
artifacts, adds comprehensive literal macOS Look Up index forms (nim-faseleh /
ZWNJ, space, and glued forms for silent-heh indefinites/ezafeh, plurals,
colloquial -هات, verbal/nominal prefixes; Arabic kaf/yeh/alef maqsura; hamza
carriers; trailing ezafeh kasreh), prevents cross-entry index collisions, fixes
BiDi/RTL directionality, styles register tags as pills, and emits Apple
Dictionary Development Kit XML plus Dark-Mode-ready CSS and plist metadata.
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

VERSION = "1.4.1"

XML_HEADER = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<d:dictionary xmlns="http://www.w3.org/1999/xhtml" '
    'xmlns:d="http://www.apple.com/DTDs/DictionaryService-1.0.rng">\n'
)
XML_FOOTER = "</d:dictionary>\n"

ZWNJ = "\u200c"
KASREH = "\u0650"
INVISIBLE_RE = re.compile(r"[\u200b\u200d\u200e\u200f\u00ad\ufeff\u202a-\u202e\u2066-\u2069\u0640]")
PERSIAN_TO_ARABIC = str.maketrans({"ی": "ي", "ک": "ك"})
DISPLAY_COMPATIBILITY = str.maketrans({"ے": "ی", "ە": "ه", "ہ": "ه", "ۂ": "ه", "ۃ": "ه"})
DISPLAY_TRANSLATION = str.maketrans({
    "ي": "ی",
    "ى": "ی",
    "ے": "ی",
    "ك": "ک",
    "ۀ": "ه",
    "ة": "ه",
    "ە": "ه",
    "ہ": "ه",
    "ۂ": "ه",
    "ۃ": "ه",
    "إ": "ا",
    "أ": "ا",
    "ٱ": "ا",
})
META_HEADWORDS = frozenset({
    "درباره این فرهنگ لغت",
    "مشاهده کلمات مرتبط",
})
PLURAL_SUFFIXES = ("هایی", "هایم", "هایت", "هایش", "های", "هات", "ها")
COLLOQUIAL_HEH_SUFFIXES = ("ای", "ی", "ام", "ات", "اش")
VERB_PREFIXES = ("نمی", "می")
COMMON_PREFIXES = ("بی", "هم", "نا", "غیر", "نیم", "ضد", "پیش", "پس")
# Aligned with Qalam's MI_EXCEPTIONS (minus real verb می+زنم).
MI_EXCEPTIONS = frozenset({
    "میان", "میز", "میزان", "میلی", "میلیون", "میلیارد", "مینا", "میرا", "میراث",
    "میوه", "میکا", "میکرب", "میکروسکوپ", "میگو", "میدان", "میل", "میله", "میم",
    "مینی", "میهن", "میخ", "میر", "میزبان", "میکرو", "میانگین", "میانسال",
    "نمیان", "میادین", "میامی",
})
NO_KASREH_ENDINGS = ("ه", "ا", "و", "ی", "ۀ", "ٔ", "ً", "ٌ", "ٍ", "ى", "ة")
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


def clean_zwnj(text: str) -> str:
    """Remove invisible junk and malformed ZWNJ (edges, doubles, beside spaces)."""
    text = xml_clean(text)
    text = INVISIBLE_RE.sub("", text)
    text = re.sub(r"\u200c+", ZWNJ, text)
    text = re.sub(r"\s*\u200c\s*", ZWNJ, text)
    text = re.sub(r"\s+", " ", text).strip(" \t\r\n" + ZWNJ)
    # Normalize rare Kurdish/Urdu compatibility letters in displayed/indexed Persian forms.
    text = text.translate(DISPLAY_COMPATIBILITY)
    return text


def fold_key(text: str) -> str:
    """Fold Persian/Arabic variants, ZWNJ, and combining marks for comparison."""
    text = unicodedata.normalize("NFKC", clean_zwnj(text)).translate(DISPLAY_TRANSLATION)
    text = text.replace(ZWNJ, "")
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


def hamza_variants(word: str) -> set[str]:
    """Generate realistic Persian/Arabic hamza-carrier spellings (e.g. مسئله / مسأله / مسألة)."""
    out: set[str] = set()
    if any(ch in word for ch in "ئأإٱؤ"):
        if "ئ" in word:
            out.add(word.replace("ئ", "أ"))
            out.add(word.replace("ئ", "ا"))
            out.add(word.replace("ئ", "ی"))
        if "أ" in word:
            out.add(word.replace("أ", "ئ"))
            out.add(word.replace("أ", "ا"))
        if "إ" in word:
            out.add(word.replace("إ", "ا"))
        if "ٱ" in word:
            out.add(word.replace("ٱ", "ا"))
        if "ؤ" in word:
            out.add(word.replace("ؤ", "و"))
            out.add(word.replace("ؤ", "ئ"))
        # Arabic teh marbuta variant for hamzated loanwords (e.g. مسأله -> مسألة).
        for base in list(out) + [word]:
            if base.endswith("ه"):
                out.add(base[:-1] + "ة")
    return out


def spacing_variants_for_prefix(word: str, canonical_stems: set[str]) -> set[str]:
    """Emit glued, ZWNJ, and space forms for verified Persian prefixes."""
    out: set[str] = set()
    if " " in word or ZWNJ in word or len(word) < 4:
        return out
    plain = fold_key(word)
    if plain in MI_EXCEPTIONS:
        return out
    for prefix in VERB_PREFIXES:
        if word.startswith(prefix) and len(word) > len(prefix) + 1:
            rest = word[len(prefix):]
            out.add(f"{prefix}{ZWNJ}{rest}")
            out.add(f"{prefix} {rest}")
            return out
    for prefix in COMMON_PREFIXES:
        if word.startswith(prefix) and len(word) >= len(prefix) + 3:
            rest = word[len(prefix):]
            if fold_key(rest) in canonical_stems:
                out.add(f"{prefix}{ZWNJ}{rest}")
                out.add(f"{prefix} {rest}")
                return out
    return out


def spacing_variants_for_plural(word: str, canonical_stems: set[str]) -> set[str]:
    """Emit glued, ZWNJ, and space forms for plural/possessive words with real stems."""
    out: set[str] = set()
    if " " in word:
        return out
    compact = word.replace(ZWNJ, "")
    for suffix in PLURAL_SUFFIXES:
        if compact.endswith(suffix):
            stem = compact[: -len(suffix)]
            if len(stem) >= 2 and fold_key(stem) in canonical_stems:
                out.add(stem + suffix)
                out.add(f"{stem}{ZWNJ}{suffix}")
                out.add(f"{stem} {suffix}")
                if suffix == "ها":
                    # Add colloquial plural possessive -هات (matches Qalam's PLURAL_SUFFIXES).
                    out.add(f"{stem}هات")
                    out.add(f"{stem}{ZWNJ}هات")
                    out.add(f"{stem} هات")
                break
    return out


def headword_lookup_variants(
    word: str,
    canonical_stems: set[str],
    is_plural_entry: bool = False,
) -> set[str]:
    """Generate literal macOS Look Up variants for a canonical headword."""
    variants: set[str] = {word, fold_key(word)}
    if ZWNJ in word:
        variants.add(word.replace(ZWNJ, " "))
        variants.add(word.replace(ZWNJ, ""))
    # Arabic kaf/yeh + final alef maqsura.
    for base in list(variants):
        arabic = base.translate(PERSIAN_TO_ARABIC)
        variants.add(arabic)
        if base.endswith("ی"):
            variants.add(base[:-1] + "ى")
    # Silent-heh ezafeh, hamza above, and ZWNJ/space indefinite forms (خانه‌ای / خانه ای / خانۀ / خانهٔ / خانه‌ی / خانه ی).
    if word.endswith("ه"):
        variants.add(word[:-1] + "ۀ")
        variants.add(word + "ٔ")
        variants.add(f"{word}{ZWNJ}ای")
        variants.add(f"{word} ای")
        variants.add(f"{word}{ZWNJ}ی")
        variants.add(f"{word} ی")
        variants.add(f"{word}{ZWNJ}ام")
        variants.add(f"{word}{ZWNJ}ات")
        variants.add(f"{word}{ZWNJ}اش")
        if " " not in word:
            variants.add(f"{word}{ZWNJ}هات")
            variants.add(f"{word}هات")
            variants.add(f"{word} هات")
    # Trailing ezafeh kasreh (e.g. کتابِ, دلِ, خوبِ, بیلِ) for consonant-final single words.
    if " " not in word and not word.endswith(NO_KASREH_ENDINGS):
        variants.add(word + KASREH)
    # Hamza carrier variants (مسئله <-> مسأله <-> مسألة, هیئت <-> هیأت, سؤال <-> سوال <-> سئوال).
    variants.update(hamza_variants(word))
    # Prefix & plural spacing triads (glued + ZWNJ + space).
    variants.update(spacing_variants_for_prefix(word, canonical_stems))
    variants.update(spacing_variants_for_plural(word, canonical_stems))
    # If this entry itself is a plural like کتاب‌ها / آنها / چیزها, ensure هات/ها spacing variants.
    if is_plural_entry and word.endswith("ها"):
        stem = word[:-2].rstrip(ZWNJ)
        if len(stem) >= 2:
            variants.add(f"{stem}{ZWNJ}ها")
            variants.add(f"{stem} ها")
            variants.add(f"{stem}ها")
            variants.add(f"{stem}{ZWNJ}هات")
            variants.add(f"{stem}هات")
            variants.add(f"{stem} هات")
    return {cleaned for v in variants if v and (cleaned := clean_zwnj(v))}


def alias_lookup_variants(alias: str, stem: str) -> set[str]:
    """Emit glued, ZWNJ, and space variants for inflection aliases."""
    variants = {alias}
    if " " not in stem and " " not in alias:
        for suffix in PLURAL_SUFFIXES:
            if alias == stem + suffix:
                variants.add(f"{stem}{ZWNJ}{suffix}")
                variants.add(f"{stem} {suffix}")
                if suffix == "ها":
                    variants.add(f"{stem}هات")
                    variants.add(f"{stem}{ZWNJ}هات")
                    variants.add(f"{stem} هات")
                break
        if stem.endswith("ه"):
            for suffix in COLLOQUIAL_HEH_SUFFIXES:
                if alias == stem + suffix:
                    variants.add(f"{stem}{ZWNJ}{suffix}")
                    variants.add(f"{stem} {suffix}")
                    break
    elif stem.endswith("ه") and alias in (f"{stem} ای", f"{stem} ی"):
        suffix = alias.split(" ", 1)[1]
        variants.add(f"{stem}{ZWNJ}{suffix}")
    return {cleaned for v in variants if v and (cleaned := clean_zwnj(v))}


def load_shards(shard_dir: Path) -> dict[str, dict]:
    """Merge every *.json shard in a directory into one dict."""
    merged: dict[str, dict] = {}
    for path in sorted(shard_dir.glob("*.json")):
        merged.update(json.loads(path.read_text(encoding="utf-8")))
    return merged


def _merge_entry_into(dst: dict, src: dict) -> None:
    """Merge two entries that collapse to the same cleaned headword."""
    dst_pos = set(dst.get("pos", []))
    dst_pos.update(src.get("pos", []))
    dst["pos"] = sorted(dst_pos)
    dst_sources = dst.setdefault("sources", {})
    for sname, defs in src.get("sources", {}).items():
        bucket = dst_sources.setdefault(sname, [])
        existing = {d.casefold() for d in bucket}
        for d in defs:
            if d.casefold() not in existing:
                bucket.append(d)
                existing.add(d.casefold())


def build(entries_dir: Path, index_dir: Path, out: Path, version: str = VERSION) -> dict:
    entries = load_shards(entries_dir)

    # Filter leaked meta/navigation entries and sanitize bad ZWNJ in headwords.
    filtered_entries: dict[str, dict] = {}
    key_remap: dict[str, str] = {}
    word_to_key: dict[str, str] = {}
    dropped_meta = 0
    zwnj_cleaned_titles = 0

    meta_folded = {fold_key(m) for m in META_HEADWORDS}
    for key, raw_entry in sorted(entries.items()):
        orig_word = raw_entry["word"]
        word = clean_zwnj(orig_word)
        if not word:
            dropped_meta += 1
            continue
        if word != orig_word:
            zwnj_cleaned_titles += 1
        stem = fold_key(word)
        if word in META_HEADWORDS or stem in meta_folded:
            dropped_meta += 1
            continue
        # If cleaning bad ZWNJ collides with an existing exact headword (e.g. آب‌ انبار -> آب‌انبار), merge it.
        if word in word_to_key:
            target_key = word_to_key[word]
            _merge_entry_into(filtered_entries[target_key], raw_entry)
            key_remap[key] = target_key
            continue
        entry = {
            "word": word,
            "stem": stem,
            "pos": list(raw_entry.get("pos", [])),
            "sources": {k: list(v) for k, v in raw_entry.get("sources", {}).items()},
        }
        filtered_entries[key] = entry
        word_to_key[word] = key
        key_remap[key] = key

    del entries, word_to_key  # Rendering owns only the filtered headwords.
    canonical_stems = {
        entry["stem"]
        for entry in filtered_entries.values()
        if " " not in entry["word"] and len(entry["stem"]) >= 2
    }

    # Reverse index: target key -> set of searchable lookup strings
    aliases_for: dict[str, set[str]] = defaultdict(set)
    index = load_shards(index_dir)
    lookup_term_count = len(index)
    for term, target in index.items():
        mapped = key_remap.get(target)
        if mapped and mapped in filtered_entries:
            cleaned_term = clean_zwnj(term)
            if cleaned_term:
                aliases_for[mapped].add(cleaned_term)

    del index, key_remap  # Reversed aliases are the only index used below.

    # Reserve exact canonical headwords and their exact folded keys so aliases never hijack them.
    canonical_literals: dict[str, str] = {}
    for key, entry in filtered_entries.items():
        canonical_literals.setdefault(entry["word"], key)
    for key, entry in filtered_entries.items():
        canonical_literals.setdefault(entry["stem"], key)

    # Track every emitted d:index globally to guarantee ZERO duplicate collisions across entries.
    emitted_d_values: set[str] = set()
    out.mkdir(parents=True, exist_ok=True)
    xml_path = out / "Morads-Dictionary.xml"
    total_d_values = 0
    cleaned_hmt = 0
    cleaned_dehkhoda = 0
    entries_written = 0

    with xml_path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(XML_HEADER)
        for key, entry in sorted(filtered_entries.items()):
            word = entry["word"]
            pos = entry.get("pos", [])
            sources = entry.get("sources", {})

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
            stem = entry["stem"]
            is_plural_entry = word.endswith("ها") and len(word.rstrip(ZWNJ)) >= 4 and fold_key(word[:-2]) in canonical_stems
            candidates: set[str] = {word}

            for variant in headword_lookup_variants(word, canonical_stems, is_plural_entry=is_plural_entry):
                owner = canonical_literals.get(variant)
                if owner is None or owner == key:
                    candidates.add(variant)

            for alias in aliases_for.get(key, set()):
                for variant in alias_lookup_variants(alias, stem):
                    owner = canonical_literals.get(variant)
                    if owner is None or owner == key:
                        candidates.add(variant)

            # Guarantee zero cross-entry duplicate d:index values.
            final_d_values: list[str] = []
            if word not in emitted_d_values:
                final_d_values.append(word)
                emitted_d_values.add(word)
            for val in sorted(candidates):
                if val == word or val in emitted_d_values:
                    continue
                owner = canonical_literals.get(val)
                if owner is not None and owner != key:
                    continue
                final_d_values.append(val)
                emitted_d_values.add(val)

            eword = html.escape(word, quote=True)
            f.write(f'<d:entry id="pde_{entries_written:06d}" d:title="{eword}">')
            for val in final_d_values:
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
        "zwnj_cleaned_titles": zwnj_cleaned_titles,
        "lookup_terms_from_web": lookup_term_count,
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
