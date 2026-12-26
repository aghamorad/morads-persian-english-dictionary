#!/bin/bash
set -euo pipefail
if [[ "$(uname -s)" != Darwin ]]; then echo 'Requires macOS.' >&2; exit 2; fi
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NAME="Morad's Persian-English Dictionary"
BUNDLE="${1:?Pass the path to $NAME.dictionary}"
exec python3 "$ROOT/install_dictionary.py" "$BUNDLE" "$NAME" "org.morads.dictionary.persian-english"
