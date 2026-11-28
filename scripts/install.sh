#!/usr/bin/env bash
# One-click installer / repair for the preparer's Mac (#158). Safe to re-run: every step
# checks first. Run via `Install Worship Deck.command`, or `bash scripts/install.sh`.
# `data/` lives in this install folder and is never touched; `.env` is only created, never overwritten.
set -uo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
interactive=0; [[ -t 0 ]] && interactive=1
say() { printf '\n▶ %s\n' "$*"; }

# 1. Xcode Command Line Tools (swift, git) — the installer window is Apple's, not ours.
say "Xcode Command Line Tools"
if ! xcode-select -p >/dev/null 2>&1; then
  xcode-select --install 2>/dev/null || true
  echo "A window opened asking to install the Command Line Tools. Finish it, then run this installer again."
  exit 2
fi

# 2. Homebrew
say "Homebrew"
if ! command -v brew >/dev/null; then
  echo "Installing Homebrew (it will ask for your Mac password once)…"
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" || true
  export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
fi
if command -v brew >/dev/null; then
  command -v soffice   >/dev/null || [[ -d /Applications/LibreOffice.app ]] || brew install --cask libreoffice
  command -v pdftoppm  >/dev/null || brew install poppler
  command -v protoc    >/dev/null || brew install protobuf
fi

# 3. Python env + package
say "Python environment"
py=""
for c in python3.13 python3.12 python3.11 python3; do
  if command -v "$c" >/dev/null && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then py="$c"; break; fi
done
if [[ -z "$py" ]] && command -v brew >/dev/null; then brew install python@3.12 && py="$(brew --prefix python@3.12)/bin/python3.12"; fi
if [[ -z "$py" ]]; then echo "No Python 3.11+ found."; else
  [[ -x .venv/bin/python ]] || "$py" -m venv .venv
  .venv/bin/python -m pip install -q --upgrade pip
  .venv/bin/python -m pip install -q -e . && echo "package installed"
  command -v protoc >/dev/null && bash scripts/gen_proto.sh
fi

# 4. .env (created once; never overwritten)
say "Settings (.env)"
if [[ ! -f .env ]]; then
  cp .env.example .env
  sed -i '' "s|^TEMPLATE_KEY=.*|TEMPLATE_KEY=$root/templates/master.key|" .env
  echo "created .env"
fi
if ! grep -q '^ESV_API_KEY=.\+' .env; then
  if (( interactive )); then
    echo "The Bible lookup needs a free ESV API key: sign up at https://api.esv.org/ (free, non-commercial)."
    read -r -p "Paste your ESV API key (or press Enter to add it later in $root/.env): " key
    [[ -n "${key:-}" ]] && sed -i '' "s|^ESV_API_KEY=.*|ESV_API_KEY=$key|" .env
  fi
fi

# 5. Launcher app
say "Worship Deck.app"
mkdir -p "$HOME/Applications"
bash scripts/make_app.sh "$HOME/Applications" >/dev/null && echo "installed ~/Applications/Worship Deck.app"
bash scripts/make_app.sh "$root" >/dev/null
# Give the double-click installers the app icon (best effort; cosmetic).
for f in "Install Worship Deck.command" "Update Worship Deck.command"; do
  swift -e 'import AppKit; let a = CommandLine.arguments; if let i = NSImage(contentsOfFile: a[1]) { NSWorkspace.shared.setIcon(i, forFile: a[2], options: []) }' \
    "$root/assets/icon/WorshipDeck.icns" "$root/$f" >/dev/null 2>&1 || true
done

# 6. Self-check, in plain words
say "Self-check"
fail=0
check() {  # check "label" "how to fix" command...
  local label="$1" fix="$2"; shift 2
  if "$@" >/dev/null 2>&1; then printf '  OK       %s\n' "$label"; else printf '  MISSING  %s — %s\n' "$label" "$fix"; fail=1; fi
}
env_has() { grep -q "^$1=.\+" .env; }
template_ok() { local t; t="$(sed -n 's/^TEMPLATE_KEY=//p' .env | tail -1)"; t="${t/#\~/$HOME}"; [[ -f "$t" ]]; }
check "Xcode Command Line Tools (swift)" "run: xcode-select --install"            command -v swift
check "Homebrew"                          "see https://brew.sh"                     command -v brew
check "LibreOffice (hymn slides)"        "run: brew install --cask libreoffice"    bash -c 'command -v soffice || [[ -d /Applications/LibreOffice.app ]]'
check "poppler (pdftoppm)"               "run: brew install poppler"               command -v pdftoppm
check "protobuf (protoc)"                "run: brew install protobuf"              command -v protoc
check "Python 3.11+ environment"         "re-run this installer"                   .venv/bin/python -c 'import worship_deck'
check "ProPresenter deck support"        "re-run this installer"                   .venv/bin/python -c 'import worship_deck.propresenter.pb.presentation_pb2'
check "ESV API key in .env"              "get a free key at https://api.esv.org/ and put it in .env as ESV_API_KEY"  env_has ESV_API_KEY
check "Keynote template (templates/master.key)" "ask the person who handed this over for master.key and put it in templates/" template_ok
check "Keynote installed"                "install Keynote from the App Store"      test -d /Applications/Keynote.app
check "ProPresenter installed"           "install ProPresenter (only needed to open the .probundle)" test -d /Applications/ProPresenter.app
echo
if (( fail )); then echo "Some items above are MISSING. Fix them, then run this installer again."; exit 1; fi
echo "Everything is OK. Open 'Worship Deck' (in ~/Applications) to start."
