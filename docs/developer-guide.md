# Developer guide — architecture, setup, Keynote template

For people working on the code. The preparer's install and weekly routine are in
[`preparer-guide.md`](preparer-guide.md); the church presentation Mac's one-time setup is in
[`church-mac-setup.md`](church-mac-setup.md).

## Build targets

The same reviewed week can be built two ways; the review page has one button per target:

- **ProPresenter 덱** *(primary)* — a ground-up ProPresenter `.pro`, packed with its media into
  a single **`.probundle`** that the operator imports on the church Mac.
- **Keynote 덱** *(fallback)* — the original Keynote `.key`, built by editing a copy of the
  church's template deck. Stays working until the ProPresenter cutover is complete
  ([#184](../../../issues/184)).

The app runs **locally on the preparer's Mac**: a FastAPI server on `127.0.0.1` plus static
review pages in the browser. The same Mac runs Apple Vision OCR on the lead sheets (assemble)
and opens the finished deck. The two targets differ in what they need from that Mac:

| | ProPresenter (`.pro`) | Keynote (`.key`) |
|---|---|---|
| How it builds | pure-Python protobuf serialization | AppleScript driving Keynote |
| Needs | the generated protobuf bindings (setup, below) | Keynote + a **logged-in GUI session** (Keynote automation needs the macOS window server) |
| Time | ~2s | ~60–90s |
| Output | `data/drafts/draft-YYYY-MM-DD.probundle` | `data/drafts/draft-YYYY-MM-DD.key` + PDF preview |

## Architecture

```mermaid
flowchart TD
    browser["🖥 browser (localhost)"] --> web

    subgraph mac ["LOCAL MAC"]
        direction TB
        web["web/app.py<br/>FastAPI + static review pages"]
        inbox[("data/inbox<br/>bulletin PDF · lead sheets · choir text")]

        subgraph assemble ["1 · assemble"]
            direction TB
            parse["parse/bulletin.py<br/>order · refs · sermon · 봉헌 hymn no. · 교회 소식"]
            lyr["lyrics/transcribe.py<br/>Vision OCR → title → song library, then gasazip.com"]
            bib["bible/verses.py<br/>개역한글 (bundled) + ESV API"]
            hym["hymn.py · bibletoppt.com<br/>찬송가 PPTX → PNG pages<br/>(no-bg for Keynote, design6 for .pro)"]
        end

        store[("store.py · data/runs/DATE.json<br/>ServiceData")]
        review["2 · human review in the web app<br/>fix text · pick songs · drop hymn pages"]
        run{"3 · build<br/>pipeline.run(date, target)"}

        subgraph pro ["ProPresenter — primary"]
            direction TB
            pbuild["propresenter/build.py<br/>fresh protobuf Presentation"]
            pbundle["propresenter/bundle.py<br/>.pro + media → one zip"]
            pout[("draft-DATE.probundle")]
            pbuild --> pbundle --> pout
        end

        subgraph key ["Keynote — fallback"]
            direction TB
            kbuild["keynote/build.py + anchors.py<br/>AppleScript edits a copy of master.key"]
            kout[("draft-DATE.key<br/>+ PDF preview")]
            kbuild --> kout
        end

        web -->|"save uploads"| inbox
        inbox --> assemble
        assemble --> store
        store <--> review
        review --> run
        run -->|"target=pro"| pbuild
        run -->|"target=keynote"| kbuild
    end

    pout -->|"import · one file to hand over"| pp["ProPresenter<br/>church Mac mini"]
    kout -->|"open"| kn["Keynote"]
    pp --> atem["ATEM → projectors / stream<br/>green lyric slides keyed over the camera"]
    kn --> atem
```

Both builders write **native, editable text** — Keynote text boxes set in place, and
ProPresenter RTF text elements serialized from scratch — never rendered images. The only
image slides are the 봉헌 (offering) hymn pages (downloaded online as a 찬송가 PowerPoint per
song, converted to images) and the deck's own artwork and media. Where they differ is where
the look comes from: the Keynote builder inherits it from the template deck and edits a copy;
the ProPresenter builder has no template and bakes the look from code
(`src/worship_deck/propresenter/styles.py`).

**How the ProPresenter path works** — the protobuf toolchain, the generation flow, and what's
inside a `.pro` — is diagrammed in
[`propresenter-architecture.md`](propresenter-architecture.md). The reasoning behind it is in
[`propresenter-generator-design.md`](propresenter-generator-design.md). Area-specific
gotchas are in [`gotchas.md`](gotchas.md).

## Setup

**System prerequisites (macOS).** For a preparer the installer
(`scripts/install.sh` + `scripts/ensure_deps.sh`) installs all of these except Keynote and its
automation permission; a developer checkout needs them too:

- **Python 3.11+** (system Python 3.9 is too old; install via Homebrew).
- **Xcode Command Line Tools** — `xcode-select --install`. Provides `swift`, used for the
  Apple Vision OCR step (`src/worship_deck/lyrics/ocr_ko.swift`) and the `.pro` text-fit
  audit (`scripts/audit_pro_layout.py`).
- **LibreOffice + poppler**, for converting the downloaded 봉헌 hymn PowerPoint to slide
  PNGs (`brew install --cask libreoffice && brew install poppler`).
- **protoc** (`brew install protobuf`), for the ProPresenter build — it generates the Python
  protobuf bindings, which are **git-ignored**, so run `scripts/gen_proto.sh` after every
  fresh checkout and in every new worktree (see
  [`propresenter-architecture.md`](propresenter-architecture.md#proto-vs-protobuf--the-one-screen-version)).
- **Keynote** with Terminal/automation permission to control it — only for the Keynote
  fallback build.

**Install and configure:**

```bash
pip install -e ".[dev]"
cp .env.example .env          # then fill in the values below
bash scripts/gen_proto.sh     # generate the ProPresenter protobuf bindings (needs protoc)
```

Fill in `.env` (git-ignored). In the installed app the **설정** page writes the first two for
you:

| Variable | What to set |
|----------|-------------|
| `ESV_API_KEY` | Free non-commercial key from [api.esv.org](https://api.esv.org/) — English verse text. |
| `TEMPLATE_KEY` | *(optional)* The Keynote template deck; defaults to `templates/master.key` (git-ignored, place locally). Keynote fallback only. |
| `WEB_PORT` | Web app port (default `8787`; `PORT=` on the command line wins). `./serve.sh` always binds `127.0.0.1`, so `WEB_HOST` is ignored. |
| `NTFY_TOPIC` | *(optional)* [ntfy.sh](https://ntfy.sh/) topic for phone push on failure — leave blank to disable. |

No Anthropic/cloud key is needed — worship-song lyrics come from the cross-week song library or
gasazip.com (no key, no account), and a sheet neither can match is resolved by the operator in
review. 봉헌 (offering) hymn slides are downloaded online per song, so there is no local hymn
directory to configure.

To build a ProPresenter deck from an already-assembled week without the web app:

```bash
python scripts/make_pro_demo.py --run YYYY-MM-DD --bundle
```

## Keynote template (fallback path only)

### Slide map

See [`config/slide_map.yaml`](../config/slide_map.yaml) — it encodes which template sections
change weekly and where their content comes from.

### Replacing the template (`master.key`) — maintenance checklist

`master.key` is a real recent deck, so it's replaced occasionally (a new seasonal design, a
re-ordered service). The build does **not** hard-code section slide indices: at build time it
dumps every slide's text once and derives each section's anchor and size from the deck's
landmark text ([#98](../../../issues/98)) — the recurring divider headings (예배의 부름 /
고백의 찬양 / 사도신경 / 성가대 찬양 / 봉 헌 / 교회 소식), the `<ref>, 개역한글` verse-label
slides (bracketed in `master.key`, bare in builds — both are accepted), and the 파송의 노래/축도/주기도문 closing (see `keynote/anchors.py`; reference
positions are documented in `config/slide_map.yaml`). A new template that keeps these
landmarks needs **no code changes**; one that breaks a landmark makes the build **fail loudly
before touching any slide** instead of silently editing the wrong ones.

So after dropping in a new `master.key`, just verify detection on it:

```bash
TEMPLATE_KEY=templates/master.key pytest -m local_only -k detect_anchors_live
```

If it fails, the error names the section whose landmark is missing/ambiguous — fix the deck
(restore the landmark slide) or extend the detection rules in `keynote/anchors.py`, then do an
eyeball build to confirm. Refreshing `tests/fixtures/master_slide_texts.json` (a sanitized
`dump_slide_texts` output — scrub member names first) is only needed when the structure
changed enough that the CI tests' reference map should follow.

The ProPresenter build has no template: its service order is the sequence of `fill_*` calls in
`propresenter/build.py`, and its fixed wording lives in `propresenter/content.py`.
