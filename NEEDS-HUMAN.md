# Needs a human (local-app epic #272)

- **Fresh-Mac install is untested.** The installer was only re-run on the dev Mac where every
  dependency already existed. On a clean Mac check: Command Line Tools prompt → re-run, Homebrew
  install (asks for a password), `brew install` steps, Gatekeeper "right-click → Open" on the
  `.command` files.
- **`templates/master.key` is not in git, and stays out (decided).** The repo is public and the
  deck is ~28 MB with church media, so it can't ship with the code. The preparer gets the file
  privately and picks it on the first-run setup page (#283, built). Each person uses their own
  free ESV key (decided; no shared key).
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
- **Release pipeline (one-time, GitHub):** after merging `local-app`, make sure Actions may push
  to `release` and force-push it (Settings → Actions → Workflow permissions: read and write, and
  no branch rule blocking `release`). Each green CI run on `main` tags the commit (CalVer),
  moves `release` and refreshes the `installer` zip; `gh workflow run release.yml -f tag=vX` rolls
  back. Installs follow `release`, so nothing reaches users until CI is green.
- **Auto-update limits:** it runs when the app opens (no background polling); an install with
  local edits to tracked files is skipped; a dependency like a new Homebrew package needs a
  re-run of the installer only if Homebrew itself is missing (`ensure_deps.sh` installs missing
  Homebrew tools on every app start, #297).
