# Preparer's guide — install and weekly routine

For whoever prepares the Sunday worship deck. You do not need to know Python or the terminal.
(A separate guide for the Sunday ProPresenter operator is planned, #182.)

## 1. Install (once)

1. Keep the `master.key` Keynote template you were handed privately — you pick it on the setup
   page in step 3. Nothing else to download first: the installer fetches the project itself.
2. Download `Install-Worship-Deck.zip` from the project's **installer** release page and unzip it.
   Double-click **`Install Worship Deck.command`**.
   - **macOS will block it the first time** ("Apple could not verify … is free of malware").
     That is normal for a file Apple hasn't reviewed. Click **Done** (not "Move to Trash"), then
     open **System Settings → Privacy & Security**, scroll to the Security section, click **Open
     Anyway** next to "Install Worship Deck.command was blocked", and enter your Mac password.
     Double-click the file again and click **Open**. You only do this once.
   - It may open Apple's Command Line Tools window — click **Install** and wait; it continues by
     itself. It asks for your Mac password once more (Homebrew).
3. The installer only installs software. The first time you open the app (next section) its
   **설정** page asks for your **own ESV API key** — everyone signs up for their own (free, takes a
   minute, non-commercial: <https://api.esv.org/>); don't share keys. Use the **테스트** button and the Keynote template (**템플릿 선택…**). Seasonal templates: add
   another `.key` the same way and switch with the dropdown.
4. The installer ends with a self-check. Every line should say `OK`. Anything `MISSING` says what to do;
   fix it and run the installer again — it is safe to re-run any time.

You also need **Keynote** and **ProPresenter** installed (ProPresenter only to open the result).

## 2. Open

Open **Worship Deck** from `~/Applications` (or the Dock). It is a normal Mac app window with its own Dock icon (menu: Open in Browser; ⌘Q quits and stops the server). It starts the server if it isn't
running and opens the review page in your browser. Opening it twice is harmless. To stop it:
`scripts/launch.sh --stop`, or just log out.

## 3. The weekly routine

1. **Upload** the bulletin PDF, the band lead-sheet images (찬양, and 설교후 찬양 if any) and
   the choir lyrics text on the home page, then **Assemble**. It reads the sheets, finds the
   lyrics on gasazip.com, looks up the Bible passages and downloads the 봉헌 hymn.
2. **Review** — use the sidebar (or ⌘↑/⌘↓, ⌘1…⌘8) to go through each section. A song with
   no confident lyric match shows candidates: pick the right one. Fix 교회소식 wording. Press
   **저장 (⌘S)**.
3. **Build** — **Keynote 덱** (~1 min, needs you logged in; leave Keynote alone meanwhile) and/or
   **ProPresenter 덱** (seconds). Afterwards use **Keynote에서 열기** or **Finder에서 보기**.
4. **Hand-edit** the deck in Keynote / ProPresenter as needed.
5. **Hand over** the `data/drafts/draft-YYYY-MM-DD.probundle` to the church Mac and import it
   in ProPresenter.

### Optional: AI helpers with Claude Code

If you have [Claude Code](https://claude.com/claude-code): open the install folder in it and run
`/prep-week YYYY-MM-DD` after Assemble. It reads the sheets with vision and suggests song
choices, section order and 교회소식 fixes. They appear in review as **제안 N** with apply
buttons; nothing changes until you press one. Without Claude Code the app works the same.

## 4. Updating

Automatic. Every time you open **Worship Deck** it checks for a new version (only versions that
passed the automated tests are offered) and installs it before starting.
The version you are running is shown next to the title on the home page (e.g. `v2026.11.29`).
If you leave the app open for days, quit (⌘Q) and open it again to get the latest. Your `data/`
and `.env` are never touched.

**Sundays are frozen:** opening the app on a Sunday never updates it, so the service runs on the
same version you prepared the deck with. If something looks stale (any day, Sunday included),
double-click **`Update Worship Deck.command`** (or run the installer again) to force an update and
re-check dependencies.

### Releasing and rolling back (maintainer)

Every merge to `main` that passes CI is released automatically: it is tagged with the day's date
(`v2026.11.29`, then `.1`, `.2` the same day), gets a GitHub Release with generated notes, and
becomes what Macs update to. If a release turns out broken, roll back to an earlier tag; every Mac
moves back to it the next time the app opens (Sunday freeze aside):

```bash
gh workflow run release.yml -f tag=v2026.11.22
```

(or Actions → Release → Run workflow). The next merge to `main` releases forward again, so merge the
fix as usual. To undo a rollback without a new merge, run it with no tag: `gh workflow run release.yml`.

## Disk space

Built decks (`.key`, PDF, `.probundle`) pile up at about 50 MB a week. Each time the app opens it
deletes weekly builds older than 8 weeks (the newest 4 weeks are always kept; past runs are never
deleted, and a deck can be rebuilt from its run in a minute). Change the number or clean now on
the **설정** page. If you hand-edit a deck and want to keep it longer, use **Save As** to put the
copy outside the app's `data/drafts` folder.

## 5. Troubleshooting

| You see | Do this |
|---|---|
| Bible lookup fails / 설정 says the key is missing | Open **설정** (⚙ on the home page), paste a key from api.esv.org, press 테스트 then 저장. No restart needed. |
| `MISSING LibreOffice` / `poppler` / `protobuf` | Quit and reopen the app — it installs missing tools on start (needs internet; it shows a notice while it works). Still missing: run the installer again, or `brew install --cask libreoffice` / `brew install poppler protobuf`. |
| Keynote build says there is no template | Open **설정** and choose the `.key` file with 템플릿 선택…. |
| "Apple could not verify … is free of malware" when opening the installer | See step 2 of Install: System Settings → Privacy & Security → **Open Anyway**. |
| Opening the app does nothing / "not installed" | Run the installer again; check `logs/server.log`. |
| Keynote build hangs or errors | Keynote must be installed and you logged in. Allow Terminal/Worship Deck to control Keynote in System Settings → Privacy & Security → Automation. |
| "가사가 비어 있는 곡" when building | A song has no lyrics: open 찬양 in review and pick a candidate or fill it in. |
| Port 8787 busy | Another copy is running; use that one, or set `WEB_PORT` in `.env`. |
