#!/bin/bash
set -euo pipefail
if [[ "$(uname -s)" != Darwin ]]; then echo 'Requires macOS.' >&2; exit 2; fi
NAME="Morad's Persian-English Dictionary"
BUNDLE="${1:?Pass the path to $NAME.dictionary}"
if [[ ! -d "$BUNDLE" || "${BUNDLE##*/}" != "$NAME.dictionary" ]]; then
  echo "ERROR: Expected a compiled $NAME.dictionary bundle." >&2; exit 2
fi
for artifact in Body.data KeyText.index EntryID.index; do
  find "$BUNDLE" -name "$artifact" -type f -print -quit | grep -q . || {
    echo "ERROR: Not a compiled Apple Dictionary bundle (missing $artifact)." >&2; exit 1
  }
done
DEST="$HOME/Library/Dictionaries/$NAME.dictionary"
mkdir -p "$(dirname "$DEST")" "$HOME/.Trash"
if [[ -e "$DEST" ]]; then
  BACKUP="$HOME/.Trash/$NAME.dictionary.$(date +%Y%m%d-%H%M%S)"
  echo "Moving existing bundle to Trash: $BACKUP"
  mv "$DEST" "$BACKUP"
fi
ditto "$BUNDLE" "$DEST"
touch "$HOME/Library/Dictionaries"
open -a Dictionary
echo "Installed. Open Dictionary > Settings, then enable \"$NAME\"."
