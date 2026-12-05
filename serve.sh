#!/usr/bin/env bash
# Start the worship-deck review/build web app — the one launcher (the serve skill execs this).
# Frees the port, loads .env, fails fast without ESV_API_KEY, then runs uvicorn on loopback.
#
# uvicorn freezes its environment at launch and does NOT read .env itself, so .env is exported
# here before exec — and editing .env while the server is up does nothing until you restart.
#
# Run it from a git worktree and it serves *that worktree's* code against the main
# checkout's .env / .venv / data — a worktree has none of those (all git-ignored), which
# is why running a worktree copy of this script used to die on "`.env`: No such file".
# Set PORT to run several at once, one per worktree:  PORT=8788 ./serve.sh
# Extra args go to uvicorn:  ./serve.sh --reload
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# --git-common-dir points at the *main* checkout's .git even from inside a worktree. It comes
# back absolute from a worktree but bare ".git" from the main checkout, so resolve it from
# $here rather than from wherever the caller happened to be standing.
main="$(cd "$here" && cd "$(git rev-parse --git-common-dir)/.." && pwd)"
cd "$main"

cli_port="${PORT:-}"   # read before .env, so a command-line PORT wins over .env's WEB_PORT
if [[ -f .env ]]; then
  set -a; source .env; set +a
else
  echo "✗ no .env in $main — copy .env.example to .env and fill it in" >&2
  exit 1
fi
[[ -n "${ESV_API_KEY:-}" ]] || {
  echo "✗ ESV_API_KEY is empty in $main/.env — Bible verse lookup will fail during assemble" >&2
  exit 1
}

# Loopback only (CLAUDE.md) — WEB_HOST in .env is deliberately ignored.
port="${cli_port:-${WEB_PORT:-8787}}"
lsof -ti:"$port" | xargs kill -9 2>/dev/null || true

# Prefer the project venv's uvicorn so an un-activated shell still works.
uvicorn_bin=uvicorn
[[ -x .venv/bin/uvicorn ]] && uvicorn_bin=.venv/bin/uvicorn

# The venv installs worship_deck editable from the main checkout, so this is what puts a
# worktree's branch ahead of it; from the main checkout itself it is a harmless no-op.
export PYTHONPATH="$here/src"
echo "→ http://127.0.0.1:${port}/  (serving $here/src)"
exec "$uvicorn_bin" worship_deck.web.app:app --host 127.0.0.1 --port "$port" "$@"
