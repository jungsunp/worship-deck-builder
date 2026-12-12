#!/usr/bin/env bash
# Kept so old habits still work — the real launcher is the repo root's ./serve.sh.
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../../../serve.sh" "$@"
