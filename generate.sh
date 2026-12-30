#!/usr/bin/env bash
# Validate every strategy with nfqws2, write configs/ and the files they need to flowseal/.
# Usage: generate.sh <flowseal repo> <built zapret2 source tree>
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
flowseal=$(realpath "$1")
zapret=$(realpath "$2")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/out"
rm -rf "$zapret/flowseal"
lua=()
# nfqws2 needs root even for a check: it sets capabilities before dropping privileges
as_root=()
[ "$(id -u)" -eq 0 ] || as_root=(sudo)
for f in lib antidpi auto; do lua+=("--lua-init=@$zapret/lua/zapret-$f.lua"); done

python3 "$here/flowseal2linux.py" "$flowseal" > "$tmp/names"
while IFS= read -r name; do
    # real install into the source tree, so nfqws2 can open every referenced file
    cp "$zapret/config.default" "$zapret/config"
    python3 "$here/flowseal2linux.py" "$flowseal" "$name" --zapret "$zapret" > /dev/null
    opt=$(. "$zapret/config" >/dev/null 2>&1; printf '%s' "$NFQWS2_OPT")
    # word splitting is intended here
    "${as_root[@]}" "$zapret/nfq2/nfqws2" --qnum=200 --intercept=0 "${lua[@]}" $opt > "$tmp/log" 2>&1 ||
        { echo "Rejected: $name"; cat "$tmp/log"; exit 1; }
    { echo "NFQWS2_ENABLE=1"
      python3 "$here/flowseal2linux.py" "$flowseal" "$name" --zapret "$zapret" --dry-run
    } > "$tmp/out/${name// /_}.conf"
done < "$tmp/names"

# publish only after every strategy has passed
rm -rf "$here/configs" "$here/flowseal"
cp -r "$tmp/out" "$here/configs"
cp -r "$zapret/flowseal" "$here/flowseal"
cp "$flowseal/LICENSE.txt" "$here/flowseal/LICENSE.txt"
git -C "$flowseal" rev-parse HEAD > "$here/configs/upstream-commit"
