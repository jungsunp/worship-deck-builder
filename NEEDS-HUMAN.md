# Needs a human (local-app epic #272)

- **Fresh-Mac install is untested.** The installer was only re-run on the dev Mac where every
  dependency already existed. On a clean Mac check: Command Line Tools prompt → re-run, Homebrew
  install (asks for a password), `brew install` steps, Gatekeeper "right-click → Open" on the
  `.command` files.
- **`templates/master.key` is not in git** (`*.key` is ignored), so a fresh clone fails the
  installer's "Keynote template" check until you hand over the file. Decide how to ship it
  (private release asset, shared drive, or commit with `git add -f`).
- **Design choice made for me (#158):** `data/` stays inside the install folder (today's layout),
  not `~/Library/Application Support`. Updates never touch it, but deleting the folder deletes runs.
- **Distribution (#275):** the updater assumes a `git clone` install (`git pull --ff-only`).
  A release-zip install would need a different update path.
- **Guide screenshots (#276)** are not included; add them from a real first run.
- **⌘1…⌘8 (#280)** may be swallowed by Chrome/Safari for tab switching in a normal browser
  window; check in your browser. ⌘↑/⌘↓ and ⌘S were verified only via synthetic key events.
- **Icon (#279):** glance at `assets/icon/worship-deck.svg` and approve the look; the
  `.command` file icons are set best-effort and may not show until Finder refreshes.
- **Port:** this checkout's `.env` uses `WEB_PORT=8788` because your own server holds 8787.
