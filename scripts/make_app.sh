#!/usr/bin/env bash
# Generate `Worship Deck.app` (#273): a small native window app (compiled here, no signing) that
# runs scripts/launch.sh from this install folder. Idempotent. Usage: make_app.sh [dest-dir]
# (default: the install folder itself). The installer also copies it to /Applications.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
dest="${1:-$root}"
app="$dest/Worship Deck.app"
rm -rf "$app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cat > "$app/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Worship Deck</string>
  <key>CFBundleDisplayName</key><string>Worship Deck</string>
  <key>CFBundleIdentifier</key><string>org.worshipdeck.launcher</string>
  <key>CFBundleExecutable</key><string>WorshipDeck</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>CFBundleIconFile</key><string>WorshipDeck</string>
  <key>WorshipDeckRoot</key><string>$root</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
cp "$root/assets/icon/WorshipDeck.icns" "$app/Contents/Resources/WorshipDeck.icns"
# Native window app (Dock icon, own menu, quits the server on exit). Falls back to a plain
# launcher script that opens the browser if swiftc isn't available.
if swiftc -O -o "$app/Contents/MacOS/WorshipDeck" "$root/launcher/WorshipDeck.swift" 2>/dev/null; then
  :
else
  cat > "$app/Contents/MacOS/WorshipDeck" <<SH
#!/bin/bash
exec "$root/scripts/launch.sh"
SH
fi
chmod +x "$app/Contents/MacOS/WorshipDeck"
echo "$app"
