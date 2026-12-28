#!/usr/bin/env bash
# Stops if a folder that others will receive holds anything personal:  tools/check-private.sh FOLDER
# Your own words to look for, one per line, go in private-words.txt. That file is never shared.
set -euo pipefail
WHERE=${1:?Give a folder}; ROOT=$(cd "$(dirname "$0")/.." && pwd); BAD=0
# Font licenses carry their designers' names and addresses, and must be passed on unchanged.
FOUND=$(grep -rnIE '[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.(com|net|org|edu|gov|io|me|co|us|dev)\b|/(Users|home)/[a-z]+/|\$[56y]\$[^ ]{12,}|BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_' "$WHERE" --exclude=check-private.sh --exclude='OFL*.txt' || true)
[ -z "$FOUND" ] || { echo "$FOUND" | cut -c1-200; BAD=1; }
if [ -f "$ROOT/private-words.txt" ]; then
  FOUND=$(grep -rniIFf <(grep -v '^[[:space:]]*$' "$ROOT/private-words.txt") "$WHERE" --exclude-dir=.git || true)
  # In your own copy the update address may name you. tools/publish.sh replaces it.
  # There, only the address it was told to use is allowed.
  [ -z "${STRICT:-}" ] || FOUND=$(OK="github.com/$STRICT/"; GIT="github.com/$STRICT.git"; while IFS= read -r L; do T=${L#"$WHERE"}; T=${T//$OK/}; T=${T//$GIT/}; grep -qiFf <(grep -v '^[[:space:]]*$' "$ROOT/private-words.txt") <<< "$T" && echo "$L"; done <<< "$FOUND" || true)
  [ -n "${STRICT:-}" ] || FOUND=$(grep -v 'github.com/[A-Za-z0-9-]*/flightpi' <<< "$FOUND" || true)
  [ -z "$FOUND" ] || { echo "$FOUND" | cut -c1-200; BAD=1; }
fi
for F in config.toml admin.json user-data network-config cache.sqlite antenna_results.csv private-words.txt update.json; do
  [ -z "$(find "$WHERE" -name "$F*" ! -path '*/tests/*' -print -quit)" ] || { echo "It contains $F"; BAD=1; }
done
[ -z "$(find "$WHERE" -type d -name logbook -print -quit)" ] || { echo "It contains a logbook"; BAD=1; }
[ $BAD = 0 ] || { echo "Personal details found. Nothing was made."; exit 1; }
echo "No personal details found."
