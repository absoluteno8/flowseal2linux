#!/usr/bin/env bash
# Install a generated strategy into /opt/zapret2.
# Usage: sudo ./install.sh ALT3      (without arguments: list strategies)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
# published configs contain this absolute path
zapret=/opt/zapret2

name=${1:-}
conf="$here/configs/${name// /_}.conf"
if [ -z "$name" ] || [ ! -f "$conf" ]; then
    echo "Usage: sudo $0 <strategy>. Available:"
    for f in "$here"/configs/*.conf; do basename "$f" .conf; done
    exit 1
fi
[ "$(id -u)" -eq 0 ] || { echo "Run with sudo" >&2; exit 1; }
[ -f "$zapret/config" ] || { echo "$zapret/config not found: install zapret2 first" >&2; exit 1; }

# copy lists, fakes and Lua files, keeping your own *-user.txt lists
mkdir -p "$zapret/flowseal"
for src in "$here"/flowseal/*/*; do
    dst="$zapret/flowseal/${src#"$here"/flowseal/}"
    case "$src" in *-user.txt) [ -e "$dst" ] && continue ;; esac
    mkdir -p "$(dirname "$dst")"
    cp "$src" "$dst"
done

# remove the old variables, then append the new ones
cp "$zapret/config" "$zapret/config.bak"
perl -0pi -e 's/^NFQWS2_OPT="[^"]*"\n?//mg; s/^NFQWS2_(ENABLE|PORTS_TCP|PORTS_UDP)=.*\n?//mg' "$zapret/config"
cat "$conf" >> "$zapret/config"

systemctl restart zapret2
echo "Installed: $name (previous config: $zapret/config.bak)"
