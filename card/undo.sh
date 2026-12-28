#!/bin/sh
# Puts the version before the last update back:  undo.sh FOLDER
# Safe to run again if the power goes while it works. The updater keeps a copy at .undo.sh, because this folder is replaced too.
set -e
cd "$1"
[ -d .previous ] || { rm -f .updating .trial; exit 0; }
for OLD in .previous/*; do
  [ -e "$OLD" ] || continue
  NAME=${OLD#.previous/}
  rm -rf "./$NAME"
  mv "$OLD" "./$NAME"
done
sync
rm -rf .previous .updating .trial
