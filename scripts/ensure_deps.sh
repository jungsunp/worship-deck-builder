#!/usr/bin/env bash
# Install any missing Homebrew tool the app needs. Called by install.sh (in a Terminal) and, with
# --app, by auto_update.sh on every app start, so a release that adds a tool installs it on restart.
# Fast when nothing is missing (only `command -v` checks). Never installs Homebrew or the Xcode
# tools (both need a password) and never waits on a prompt: on failure it logs and, with --app,
# tells the preparer in Korean. Adding a tool here? Also add it to settings.dependencies() (the
# /setup page list) and install.sh's self-check. Callers put Homebrew on PATH.
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 0
app=0; out=/dev/stdout; in=/dev/stdin
[[ "${1:-}" == "--app" ]] && { app=1; out=logs/update.log; in=/dev/null; export NONINTERACTIVE=1; mkdir -p logs; }

# label|brew install args|check (shell, true when present; last, so it may contain "|")
DEPS=(
  "LibreOffice|--cask libreoffice|command -v soffice || [[ -d /Applications/LibreOffice.app ]]"
  "poppler|poppler|command -v pdftoppm"
  "protobuf|protobuf|command -v protoc"
)

log() { if ((app)); then echo "$(date '+%F %T') deps: $*" >> "$out"; else echo "$*"; fi; }
alert() {  # non-blocking: launch.sh's output is read by the app window, so detach fully
  ((app)) || return 0
  osascript -e activate -e "display alert \"Worship Deck\" message \"$1\" giving up after ${2:-600}" \
    </dev/null >/dev/null 2>&1 &
  alert_pid=$!
}

missing=()
for d in "${DEPS[@]}"; do
  IFS='|' read -r label args check <<<"$d"
  bash -c "$check" >/dev/null 2>&1 || missing+=("$label|$args")
done
((${#missing[@]})) || exit 0

names="$(printf '%s\n' "${missing[@]}" | cut -d'|' -f1 | paste -sd, -)"
if ! command -v brew >/dev/null; then
  log "missing $names, but Homebrew is not installed"
  alert "필요한 프로그램($names)이 없는데 Homebrew가 설치되어 있지 않습니다. 'Install Worship Deck.command'를 더블클릭해 다시 설치해 주세요."
  exit 0
fi

alert "필요한 프로그램($names)을 설치하고 있습니다. 몇 분 걸릴 수 있으니 창을 닫지 말고 기다려 주세요." 1800
failed=()
for m in "${missing[@]}"; do
  IFS='|' read -r label args <<<"$m"
  log "installing $label (brew install $args)"
  # brew refreshes its formula list here (only when something is missing): a stale cask can 404.
  # shellcheck disable=SC2086  # args is "--cask name" or "name"
  if brew install $args <"$in" >> "$out" 2>&1; then
    log "installed $label"
    [[ "$label" == protobuf && -x .venv/bin/python ]] && bash scripts/gen_proto.sh >/dev/null 2>&1
  else
    log "brew install $args FAILED"; failed+=("$label")
  fi
done
[[ -n "${alert_pid:-}" ]] && kill "$alert_pid" 2>/dev/null

if ((${#failed[@]})); then
  alert "프로그램 설치에 실패했습니다: $(IFS=,; echo "${failed[*]}"). 인터넷 연결을 확인한 뒤 앱을 다시 시작하거나, 'Install Worship Deck.command'를 더블클릭해 주세요."
fi
exit 0
