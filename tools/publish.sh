#!/usr/bin/env bash
# Makes the copy of this project that everyone may see:  tools/publish.sh OWNER/NAME [FOLDER]
# Its commits are by "Flight board". It has no private history, no design files and no private notes, and it points boards at OWNER/NAME.
# This only fills FOLDER (dist/public). Nothing is uploaded; the last lines say how.
set -euo pipefail
cd "$(dirname "$0")/.."
REPO=${1:?Give the public repository, such as someone/flight-board}; OUT=${2:-dist/public}
[[ "$REPO" =~ ^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$ ]] || { echo "Write it as OWNER/NAME"; exit 1; }
[ -z "$(git status --porcelain)" ] || { echo "Commit your changes first."; exit 1; }
rm -rf "$OUT"; mkdir -p "$OUT"
git archive HEAD -- . ':!design' ':!docs' | tar -x -C "$OUT"
WAS=$(sed -nE 's#^from = "https://github.com/([^/]+/[^/]+)/.*#\1#p' config.example.toml)
grep -rlF "github.com/$WAS" "$OUT" | while read -r F; do sed "s#github.com/$WAS#github.com/$REPO#g" "$F" > "$F.new"; cat "$F.new" > "$F"; rm "$F.new"; done
sed '/design\/mockups\|docs\/superpowers/d; /leaves `design/d' "$OUT/CLAUDE.md" > "$OUT/x"; mv "$OUT/x" "$OUT/CLAUDE.md"
STRICT="$REPO" bash tools/check-private.sh "$OUT"
cd "$OUT"
export GIT_AUTHOR_NAME="Flight board" GIT_AUTHOR_EMAIL="flight-board@invalid" GIT_COMMITTER_NAME="Flight board" GIT_COMMITTER_EMAIL="flight-board@invalid"
export GIT_CONFIG_GLOBAL=/dev/null
git init -q -b main
# Add to what is already public, so that nobody's copy breaks. A new repository starts with this one commit.
if GIT_TERMINAL_PROMPT=0 git -c credential.helper= fetch -q "https://github.com/$REPO" main 2>/dev/null; then git update-ref refs/heads/main FETCH_HEAD; fi
git add -A; git commit -qm "${NOTES:-Flight board $(cat VERSION)}"
git log --format='%h %an <%ae>, %s'
echo "Ready in $OUT for github.com/$REPO"
