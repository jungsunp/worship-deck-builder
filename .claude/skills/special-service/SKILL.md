---
name: special-service
description: Create or edit a special-service Keynote deck (성탄절/Christmas, 추수감사절/Thanksgiving, 부활절/Easter, 연합예배, 임직식 and other services that don't follow the weekly order) from a cue sheet, in one agreed visual theme. Covers the plan, collecting lyrics/verses/videos/bulletin news, building, in-place edits, updated cue sheets and the final check. Use it whenever the user mentions a special or holiday service, a 큐시트 / cue sheet / "queue sheet", a seasonal slide theme, or wants changes to a deck built this way, even if they don't say "skill". Not for the normal weekly deck, which the review app builds.
---

# Special-service deck

A few services a year have their own order, performers and look. The first one took many
rounds because slides came before decisions. So settle things in this order, and let the user
confirm each before the next: **style → written plan → materials → build → edits in place →
final check.** Changing a line in a plan takes seconds; changing 250 slides does not.

Read [references/keynote.md](references/keynote.md) before writing any AppleScript. Every entry
there cost a hang, a crash or a wrong-looking slide.

## Where things live

Everything is under git-ignored `data/` because it holds member names. Never commit it.

- Kit: `data/special-service-kit/<occasion>-<year>/` with `PLAN.md`, `materials/` (everything
  received, copied in), `build/` (scripts, dumps) and art output.
- Deck: `data/drafts/<occasion>-<YYYY-MM-DD>.key`.
- Worked example, if present on this Mac: `data/special-service-kit/christmas-2026/`.
  `build_deck.py` builds a whole deck in one AppleScript run; `cran.py` recolours template art
  and renders the blinking loops; `build/edit*.py` are in-place edits. Start from these.

If the service keeps the normal weekly order and only needs a seasonal look, a re-skinned
template through the normal weekly build may be enough. Ask which it is.

## 1. Style

Show a few real 1920x1080 mockups (start, section title, verse, lyric bar, label, news), not
descriptions. The user often has a template in mind (e.g. Canva): ask for a link or a PDF
export. Settle the colour, title font, background art, lyric bar and label. Once chosen, use it
on **every** full-screen slide: one plain verse or news slide among themed ones was sent back.

Defaults the user chose before; offer them, don't assume them:
- Realistic art, slightly subdued colours, lights that blink gently.
- A serif Korean title (Nanum Myeongjo), Apple SD Gothic Neo for body text.
- Chroma green behind everything that happens on stage, so nothing in the art may be close to
  that green.

## 2. Plan from the cue sheet

Write `PLAN.md`: one row per cue-sheet row with time, title on screen, line under it, who, the
slides it gets, and ✅ have / ⏳ need. List your assumptions under it. Show the user the plan and
the list of what is missing before building.

Standard section, the same as `master.key` so the operator has nothing new to learn:
1. Title slide
2. **Two** label slides on green: top left, then bottom center
3. **One** empty green
4. The section's slides, then one empty green to clear the screen

More variants overwhelm the operator (five label positions were cut to two). Bible readings
skip the title slide and open on the verse. Put times, people, light cues and song section names
in presenter notes, not on screen.

## 3. Materials

Copy each item into `materials/` as it arrives and tick it off in the plan.

- **Lyrics:** use the text the user sends, the band's sheet or gasazip, and move it by script
  from the source into the deck. Don't type lyrics from memory or repeat them in chat. A
  different translation on gasazip is a wrong match. Keep the order as sent; fix only clear typos
  and report each one.
- **Language per song:** ask. Either Korean large with English small underneath, or one language.
- **Repeats:** write out `×2` / `×4` as real slides so the operator only presses next. For one
  short line repeated many times, use one slide with a "stay here" note.
- **Verses:** Korean and English side by side. If the pastor sent slides, follow their split,
  translation and layout.
- **Bulletin:** sermon title and 교회 소식. One slide per numbered item, after a welcome slide,
  without the recruiting boxes. Point out wording that won't fit this service ("2부 예배 후" when
  there is one service; "있습니다" about something that already happened). Ask before rewording.
- **Video:** ask whether the file is final, and note its length and whether it has sound.

A missing item gets a **skipped** placeholder slide, so the rest can go ahead.

## 4. Build

Build the deck once with a script that refuses to overwrite an existing file, then read every
slide's text back and compare it with the sources.

## 5. Edit in place

After the first build the user edits the deck by hand too. **Never rebuild it.** For every change:

```bash
PY=.venv/bin/python; T=.claude/skills/special-service/scripts/deck.py   # repeat in each call
$PY $T dump  <deck.key> before.json      # then diff against your last dump: shows the user's edits
$PY $T diff  last.json before.json
$PY $T backup <deck.key> <label>         # copy beside the deck, never overwrites
#  ... your edit script ...
$PY $T clean <deck.key>                  # hides unused "click to edit" boxes, saves
$PY $T dump  <deck.key> after.json
$PY $T diff  before.json after.json      # only the slides you meant to change may be listed
$PY $T sheet <deck.key> out.png --slides 2,63,240-246
```

Then look at the sheet yourself. The text comparison can't see overlaps, odd line breaks or
text that shrank to fit.

In edit scripts:
- Work from the last slide to the first, so slide numbers stay valid.
- Before each change, check that the slide starts with the text you expect; stop if it doesn't.
- Stop the whole chain when a step fails (`set -o pipefail`, `&&`; don't pipe the edit to
  `tail`). Once a notes step ran after a failed edit and wrote to the wrong slides.
- Save the text first and set presenter notes in a separate last pass.

Keep the user's own edits even when they differ from yours. If one causes a visible problem,
fix it in a way that keeps their intent, and tell them.

**Updated cue sheet:** copy it into `materials/`, render old and new, and compare them instead of
assuming the order moved. Marks added on a phone are annotations that pdftotext and poppler may
drop, so render with PDFKit or Preview too. Change only what changed.

After each round, tell the user the new slide count, which slide numbers moved, what is still
missing, and any wording of yours they should check. Send the sheet image.

## 6. Final check

On this Mac: no skipped placeholders, no unused boxes, every plan row ✅, slide order matches the
latest cue sheet, and the file passes `unzip -tq`.

Exported images don't show motion, sound or the camera key, so don't report those as tested. Ask
the user to check on the church Mac: no missing-font warning, the lights blink, the video plays
with sound, the green keys cleanly over the live camera, and the operator can see the presenter
notes. Tell them which single `.key` file to copy, since the backups sit beside it.
