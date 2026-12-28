#!/usr/bin/env bash
# Runs every test, a few groups at a time, so it finishes sooner:  tools/test.sh
cd "$(dirname "$0")/.."
OUT=$(mktemp -d); trap 'rm -rf "$OUT"' EXIT
export OUT PYTHONDONTWRITEBYTECODE=1
GROUPS_=$(grep -oE '^class [A-Za-z]+\(unittest' tests/test_*.py | sed -E 's/(.*)\.py:class (.*)\(unittest/\1.\2/; s#/#.#')
echo "$GROUPS_" | xargs -P 4 -I{} sh -c 'python3 -W ignore -m unittest {} > "$OUT/{}" 2>&1 || cat "$OUT/{}"'
RAN=$(cat "$OUT"/* | awk '/^Ran /{n+=$2} END{print n+0}'); BAD=$(cat "$OUT"/* | grep -cE '^(ERROR|FAIL):'); ALL=$(cat tests/test_*.py | grep -cE '^    def test_')
echo "Ran $RAN of $ALL tests, $BAD failed"
[ "$BAD" = 0 ] && [ "$RAN" = "$ALL" ]
