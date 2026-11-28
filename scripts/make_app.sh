#!/usr/bin/env bash
# Generate `Worship Deck.app` (#273): a tiny shell-script app bundle (no signing needed) that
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
  <key>LSUIElement</key><true/>
</dict></plist>
PLIST
cp "$root/assets/icon/WorshipDeck.icns" "$app/Contents/Resources/WorshipDeck.icns"
cat > "$app/Contents/MacOS/WorshipDeck" <<SH
#!/bin/bash
exec "$root/scripts/launch.sh"
SH
chmod +x "$app/Contents/MacOS/WorshipDeck"
echo "$app"
