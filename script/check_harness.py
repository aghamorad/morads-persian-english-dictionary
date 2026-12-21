#!/usr/bin/env python3
"""Persian-English Dictionary & Thesaurus PWA drift & mobile UX guard (stdlib only)."""
from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
ERRORS: list[str] = []


def check(cond: bool, msg: str) -> None:
    if cond:
        print(f"PASS  {msg}")
    else:
        print(f"FAIL  {msg}")
        ERRORS.append(msg)


def main() -> int:
    html = (ROOT / "web/index.html").read_text(encoding="utf-8")
    sw = (ROOT / "web/sw.js").read_text(encoding="utf-8")
    manifest = json.loads((ROOT / "web/manifest.webmanifest").read_text(encoding="utf-8"))

    check(manifest.get("display") == "standalone", "manifest.webmanifest uses standalone display")
    check("user-scalable=no" not in html and "maximum-scale=1" not in html, "index.html allows pinch zoom")
    for token in (
        "viewport-fit=cover",
        "100dvh",
        "overscroll-behavior:none",
        "prefers-reduced-motion",
        'inputmode="search"',
        'enterkeyhint="search"',
        'aria-current="page"',
        "paneThesaurus",
        "navThesaurus",
        "Made by Morad",
        "benign-monster-octopus.png",
        "SKIP_WAITING",
    ):
        check(token in html, f"index.html includes {token}")
    check("SKIP_WAITING" in sw, "sw.js handles SKIP_WAITING in-app update message")
    check((ROOT / "web/benign-monster-octopus.png").is_file(), "web/benign-monster-octopus.png is bundled")
    check("rant-game" not in html.lower() and "/rant" not in html.lower(), "index.html does not expose private RANT")
    check("Benign Monster Works" not in html and "Benign Monster Studios" not in html, "uses strictly 'Benign Monster'")

    sw_ver = re.search(r'"(morad-persian-dictionary-v\d+)"', sw)
    html_ver = re.search(r'"(morad-persian-dictionary-v\d+)"', html)
    check(bool(sw_ver and html_ver and sw_ver.group(1) == html_ver.group(1)),
          f"sw.js ({sw_ver.group(1) if sw_ver else '?'}) matches index.html ({html_ver.group(1) if html_ver else '?'})")

    print(f"\nPersian Dictionary & Thesaurus PWA harness: {len(ERRORS)} failure(s).")
    return 1 if ERRORS else 0


if __name__ == "__main__":
    raise SystemExit(main())
