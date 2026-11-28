#!/usr/bin/env bash
# Update this install from the `release` branch (CI only advances it after tests pass).
# Called by launch.sh before the server starts, so "restart the app" picks up new versions.
# Best-effort: never blocks or breaks startup; only touches installs that follow `release`
# with no local edits, so a developer's checkout is left alone. Never touches data/ or .env.
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root" || exit 0
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
log() { mkdir -p logs; echo "$(date '+%F %T') $*" >> logs/update.log; }

[[ "$(git rev-parse --abbrev-ref HEAD 2>/dev/null)" == "release" ]] || exit 0
[[ -z "$(git status --porcelain --untracked-files=no 2>/dev/null)" ]] || { log "skip: local changes"; exit 0; }
timeout_cmd() { perl -e 'alarm shift; exec @ARGV' "$@"; }
timeout_cmd 15 git fetch --quiet origin release 2>/dev/null || { log "skip: offline"; exit 0; }

old="$(git rev-parse HEAD)"
[[ "$old" == "$(git rev-parse FETCH_HEAD)" ]] && exit 0
git merge --ff-only --quiet FETCH_HEAD 2>/dev/null || { log "skip: cannot fast-forward"; exit 0; }
changed="$(git diff --name-only "$old" HEAD)"
log "updated $old -> $(git rev-parse HEAD)"

if grep -qE '^(pyproject.toml|src/worship_deck/propresenter/proto/)' <<<"$changed"; then
  .venv/bin/python -m pip install -q -e . >> logs/update.log 2>&1 || log "pip failed"
  command -v protoc >/dev/null && bash scripts/gen_proto.sh >> logs/update.log 2>&1
fi
# A changed launcher/icon needs the app rebuilt (takes effect on the next launch).
if grep -qE '^(launcher/|scripts/make_app.sh|assets/icon/)' <<<"$changed"; then
  bash scripts/make_app.sh "$HOME/Applications" >> logs/update.log 2>&1 || log "app rebuild failed"
fi
exit 0
