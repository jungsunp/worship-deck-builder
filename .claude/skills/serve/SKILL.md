---
name: serve
description: Start the worship-deck review/build web app (FastAPI/uvicorn) with the project .env loaded, so Bible lookups and lyric transcription actually work. Use whenever the user wants to "start/run the server", or after an assemble fails with "ESV_API_KEY not set".
---

# Start the web app

The review/build app is a long-running FastAPI server (static HTML pages + JSON endpoints).
The operator hits it in a browser to review the week's auto-detected content and trigger the
ProPresenter or Keynote build.

## How to run

The repo root's `./serve.sh` is the one launcher (free the port → load `.env` → fail fast on
an empty `ESV_API_KEY` → exec uvicorn). `.claude/skills/serve/serve.sh` just execs it. From the
repo root (or a worktree):

```bash
./serve.sh                     # 127.0.0.1:8787 (local only)
./serve.sh --reload            # add local-dev auto-reload
PORT=8788 ./serve.sh           # a second server, e.g. from a worktree
```

It always binds loopback (`127.0.0.1`). The port is `PORT`, else `WEB_PORT` from `.env`, else
8787; `WEB_HOST` is ignored. Run from a git worktree, it serves that worktree's `src` against the
main checkout's `.env` / `.venv` / `data`.

When asked to start the server, run this with `run_in_background: true` (it blocks), then report
the URLs it printed.

## Why a launcher and not a bare `uvicorn` command

This is the bug that has bitten twice: **uvicorn freezes its environment at startup and does NOT
auto-load `.env`.** Launching `uvicorn …` from a shell that never exported the env gives a server
where:

- `ESV_API_KEY` is empty → assemble dies with `RuntimeError: ESV_API_KEY environment variable is
  not set` at the Bible-verse step;
- `TEMPLATE_KEY` is unset → the build step can't find the master deck.

Editing `.env` while the server is already up changes nothing — you must stop it and start again.
The launcher exports the whole `.env` (`set -a; source .env; set +a`) **before** exec'ing uvicorn,
and fails fast if `ESV_API_KEY` is empty.

## Prerequisites (one-time)

- `pip install -e ".[dev]"` into the project venv (the script prefers `.venv/bin/uvicorn`).
- `.env` filled in (`ESV_API_KEY`, `TEMPLATE_KEY`).
- Xcode Command Line Tools for the Apple Vision OCR step (`swift`).

## After starting

Tell the user the URL the script printed, and that editing `.env` later requires a
restart (re-run this skill) to take effect.
