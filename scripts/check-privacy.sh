#!/bin/sh
# Keep matched text out of CI logs.
set -eu

cd "$(git rev-parse --show-toplevel)"

pattern='(^|[^0-9.])10[.]25[.]([0-9]{1,3}[.][0-9]{1,3}([^0-9.]|$)|[^0-9]|$)|/[U]sers/[[:alnum:]_.-]+|/[h]ome/[[:alnum:]_][[:alnum:]_.-]*/|(^|[^[:alnum:]])[c]ortexos([^[:alnum:]]|$)|[[:alnum:]_.%+-]*([h]eitor|[m]orsch|[i]ngrid)[[:alnum:]_.%+-]*@[[:alnum:].-]+[.][[:alpha:]]{2,}'
status=0
git grep -IqEi -e "$pattern" -- . || status=$?
# The page's script is committed packed (scripts/pack_page.py): check its unpacked text too.
if [ "$status" = 1 ]; then
  page=$(python3 scripts/pack_page.py --unpack < src/embedder/ui/app.html) || exit 2
  if printf '%s\n' "$page" | grep -qEi -e "$pattern"; then status=0; fi
fi
case "$status" in
  0) echo 'Privacy check failed. Replace owner-specific details with placeholders.' >&2; exit 1 ;;
  1) exit 0 ;;
  *) exit "$status" ;;
esac
