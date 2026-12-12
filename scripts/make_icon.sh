#!/usr/bin/env bash
# Rebuild assets/icon/WorshipDeck.icns (+ the web favicon) from the SVG master (#279). macOS only.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; cd "$root/assets/icon"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
qlmanage -t -s 1024 -o "$tmp" worship-deck.svg >/dev/null 2>&1
master="$tmp/worship-deck.svg.png"; set="$tmp/WorshipDeck.iconset"; mkdir "$set"
for s in 16 32 128 256 512; do
  sips -z $s $s "$master" --out "$set/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) "$master" --out "$set/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$set" -o WorshipDeck.icns
# the in-app logo/favicon is the artwork without the Dock-icon margin
sed 's|viewBox="0 0 1024 1024"|viewBox="64 64 896 896"|' worship-deck.svg > "$root/src/worship_deck/web/static/favicon.svg"
echo "wrote assets/icon/WorshipDeck.icns and static/favicon.svg"
