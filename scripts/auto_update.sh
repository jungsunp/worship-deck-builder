#!/usr/bin/env bash
# Update this install from the `release` branch (moved only by the Release workflow: a version
# promoted by hand after CI passed, or an older version for a rollback — this follows it backwards too).
# Called by launch.sh before the server starts, so "restart the app" picks up new versions.
# Sundays are frozen (the deck runs on the code it was prepared with); `--now` skips the freeze.
# Best-effort: never blocks or breaks startup; only touches installs that follow `release`
# with no local edits, so a developer's checkout is left alone. Never touches data/ or .env.
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root" || exit 0
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
log() { mkdir -p logs; echo "$(date '+%F %T') $*" >> logs/update.log; }

[[ "${1:-}" == "--now" || "$(date +%u)" != 7 ]] || { log "skip: Sunday freeze"; exit 0; }
[[ "$(git rev-parse --abbrev-ref HEAD 2>/dev/null)" == "release" ]] || exit 0
[[ -z "$(git status --porcelain --untracked-files=no 2>/dev/null)" ]] || { log "skip: local changes"; exit 0; }
# Install any missing system tool on every start (retries a failed one), using the updated list.
trap '[[ -f scripts/ensure_deps.sh ]] && mkdir -p logs && bash scripts/ensure_deps.sh --app </dev/null >> logs/update.log 2>&1' EXIT
timeout_cmd() { perl -e 'alarm shift; exec @ARGV' "$@"; }
timeout_cmd 15 git fetch --quiet --tags origin +refs/heads/release:refs/remotes/origin/release 2>/dev/null || { log "skip: offline"; exit 0; }

old="$(git rev-parse HEAD)"
[[ "$old" == "$(git rev-parse origin/release)" ]] && exit 0
if git merge-base --is-ancestor HEAD origin/release; then
  git merge --ff-only --quiet origin/release 2>/dev/null || { log "skip: cannot fast-forward"; exit 0; }
elif git merge-base --is-ancestor origin/release HEAD; then  # rollback: release moved backwards
  git reset --keep --quiet origin/release 2>/dev/null || { log "skip: cannot roll back"; exit 0; }
else
  log "skip: release diverged from this install"; exit 0
fi
changed="$(git diff --name-only "$old" HEAD)"
log "updated $old -> $(git rev-parse HEAD) ($(git describe --tags --always))"

if grep -qE '^(pyproject.toml|src/worship_deck/propresenter/proto/)' <<<"$changed"; then
  .venv/bin/python -m pip install -q -e . >> logs/update.log 2>&1 || log "pip failed"
  command -v protoc >/dev/null && bash scripts/gen_proto.sh >> logs/update.log 2>&1
fi
# A changed launcher/icon needs the app rebuilt — both copies install.sh makes, since either may be
# the one in the Dock. The running app notices its rebuilt binary and reopens itself (WorshipDeck.swift).
if grep -qE '^(launcher/|scripts/make_app.sh|assets/icon/)' <<<"$changed"; then
  for d in "$HOME/Applications" "$root"; do
    bash scripts/make_app.sh "$d" >> logs/update.log 2>&1 || log "app rebuild failed: $d"
  done
fi
exit 0
