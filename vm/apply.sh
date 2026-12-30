#!/usr/bin/env bash
# Pull Flowseal, apply the chosen strategy, roll back if nfqws2 does not start.
set -euo pipefail
: "${STRATEGY:=general}"
: "${ZAPRET:=/opt/zapret2}"
: "${BASE:=/opt/flowseal-update}"
: "${STATE:=/var/lib/flowseal-update}"
repo="$BASE/upstream"

mkdir -p "$STATE"
[ -d "$repo/.git" ] || git clone -q https://github.com/Flowseal/zapret-discord-youtube "$repo"
git -C "$repo" fetch -q origin main
git -C "$repo" reset -q --hard origin/main
want="$(git -C "$repo" rev-parse HEAD) $STRATEGY $(sha256sum "$BASE/flowseal2linux.py" | cut -c1-16)"
[ "$want" = "$(cat "$STATE/applied" 2>/dev/null || true)" ] && exit 0

cp -a "$ZAPRET/config" "$STATE/config.prev"
rm -rf "$STATE/flowseal.prev"
[ ! -d "$ZAPRET/flowseal" ] || cp -a "$ZAPRET/flowseal" "$STATE/flowseal.prev"

rollback() {
    echo "Update failed, restoring the previous config" >&2
    cp -a "$STATE/config.prev" "$ZAPRET/config"
    if [ -d "$STATE/flowseal.prev" ]; then
        rm -rf "$ZAPRET/flowseal"
        cp -a "$STATE/flowseal.prev" "$ZAPRET/flowseal"
    fi
    systemctl restart zapret2
    exit 1
}

python3 "$BASE/flowseal2linux.py" "$repo" "$STRATEGY" --zapret "$ZAPRET" || rollback
systemctl restart zapret2 || rollback
sleep 5
pgrep -x nfqws2 > /dev/null || rollback
echo "$want" > "$STATE/applied"
