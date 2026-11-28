#!/bin/bash
# Double-click to install or repair Worship Deck (#158). This one file is enough: if the project
# isn't next to it yet, it downloads the project first (into ~/WorshipDeck), then installs.
# Overrides for testing: REPO, BRANCH, DEST, NO_OPEN=1.
REPO="${REPO:-https://github.com/jungsunp/worship-deck-builder.git}"
BRANCH="${BRANCH:-release}"
here="$(cd "$(dirname "$0")" && pwd)"

if [[ -f "$here/scripts/install.sh" ]]; then
  root="$here"
else
  root="${DEST:-$HOME/WorshipDeck}"
  # git comes with Apple's Command Line Tools; install them first and wait (no re-run needed).
  if ! xcode-select -p >/dev/null 2>&1; then
    echo "Installing Apple's Command Line Tools — click Install in the window that appears…"
    xcode-select --install 2>/dev/null
    until xcode-select -p >/dev/null 2>&1; do sleep 5; done
  fi
  if [[ -d "$root/.git" ]]; then
    git -C "$root" pull --ff-only || true
  else
    git clone --branch "$BRANCH" "$REPO" "$root" || { echo "Download failed — check your internet connection."; echo "Done — you can close this window."; read -r -p "Press Enter to close." _; exit 1; }
  fi
fi

cd "$root" || exit 1
bash scripts/install.sh
status=$?
if (( status == 0 )) && [[ -z "${NO_OPEN:-}" ]]; then open "$HOME/Applications/Worship Deck.app"; fi
echo; echo "Done — you can close this window."; read -r -p "Press Enter to close." _
exit $status
