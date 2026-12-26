"""Mobile review/trigger web app (FastAPI), reached from the phone over Tailscale.

Flow: see the week's auto-detected songs / announcements / verses, reorder songs and fix
lyric line breaks, then tap Generate. The app calls pipeline.run() on the Mac and returns
a PDF preview of the draft. This is the human-in-the-loop checkpoint.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import asdict, fields
from pathlib import Path

import httpx
from fastapi import BackgroundTasks, Body, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from worship_deck import cleanup, hymn, library, obs, parse, photos, pipeline, settings, store
from worship_deck.bible import verses
from worship_deck.keynote import build as keynote_build
from worship_deck.lyrics import linebreak
from worship_deck.lyrics import online as lyrics_online
from worship_deck.lyrics import sections as lyrics_sections
from worship_deck.lyrics import suggest as lyrics_suggest
from worship_deck.lyrics import transcribe as lyrics_transcribe
from worship_deck.lyrics.choir import parse_choir_text
from worship_deck.parse import ServiceData

app = FastAPI(title="Worship Deck")


@app.on_event("startup")
def _prune_old_builds() -> None:
    """Drop weekly builds past KEEP_BUILD_WEEKS (they regenerate from the run); never fails startup."""
    try:
        cleanup.prune()
    except Exception:  # noqa: BLE001 - housekeeping must not stop the app from starting
        obs.configure_logging().exception("pruning old builds failed")

# Pages are static files (#131): app.py is API-only. review.html reads its date from
# location.pathname, so one file serves every /review/{date}. Shared tokens in app.css.
STATIC_DIR = Path(__file__).parent / "static"


class _RevalidatingStatic(StaticFiles):
    """Shared CSS/JS are edited between app updates; without this the webview keeps stale ones."""

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["Cache-Control"] = "no-cache"
        return resp


app.mount("/static", _RevalidatingStatic(directory=STATIC_DIR), name="static")

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}

# Parsed/transcribed fields that are also editable in the review UI. PUT /runs records which of
# these the operator changed (ServiceData.edited_fields) so a re-assemble preserves them (#105).
_EDITABLE_PARSED = (
    "worship_songs",
    "choir_song",
    "confession_song",
    "worship_after_sermon",
    "announcements",
    "offering_hymn_number",
    "offering_hymn_title",
    "sermon_title",
    "sermon_ref",
)

# Human-readable labels for the re-assemble confirmation (#105): names exactly which sections a
# re-assemble will keep vs overwrite, so the operator can review before re-assembling.
_EDIT_LABELS = {
    "worship_songs": "찬양 songs (edited lyrics/order)",
    "choir_song": "성가대 choir lyrics (edited)",
    "confession_song": "고백의 찬양 lyrics (edited)",
    "worship_after_sermon": "설교후 찬양 lyrics (edited)",
    "announcements": "교회소식 announcements (edited)",
    "offering_hymn_number": "봉헌 hymn number (edited)",
    "offering_hymn_title": "봉헌 hymn title (edited)",
    "sermon_title": "말씀 sermon title (edited)",
    "sermon_ref": "말씀 Bible ref (edited)",
}
_REFRESH_LABELS = {
    "worship_songs": "찬양 songs (re-transcribed)",
    "choir_song": "성가대 choir lyrics (re-parsed from inbox text)",
    "confession_song": "고백의 찬양 lyrics (re-transcribed)",
    "worship_after_sermon": "설교후 찬양 lyrics (re-transcribed)",
    "announcements": "교회소식 announcements (re-parsed)",
    "offering_hymn_number": "봉헌 hymn number",
    "offering_hymn_title": "봉헌 hymn title",
    "sermon_title": "말씀 sermon title",
    "sermon_ref": "말씀 Bible ref",
}


def _kept_on_reassemble(existing: ServiceData, edited: list[str]) -> list[str]:
    """Labels for the review edits a re-assemble would preserve, for the confirm dialog (#105).

    `edited` is existing.edited_fields minus the sections whose inbox input changed.
    """
    kept: list[str] = []
    # Unedited choir/confession with no inbox input are carried over as-is (edited ones are
    # covered by _EDIT_LABELS below; with inbox input present they refresh instead).
    if (
        existing.choir_song.get("title")
        and "choir_song" not in edited
        and _choir_text() is None
    ):
        kept.append("성가대 choir lyrics")
    if (
        existing.confession_song.get("title")
        and "confession_song" not in edited
        and _confession_path() is None
        and _confession_pick() is None
        and _confession_text() is None
    ):
        kept.append("고백의 찬양 lyrics")
    if (
        existing.worship_after_sermon
        and "worship_after_sermon" not in edited
        and not _sermon_song_paths()
        and _sermon_song_text() is None
    ):
        kept.append("설교후 찬양 lyrics")
    if existing.offering_hymn_verses:
        kept.append("봉헌 verse picks (" + ", ".join(str(v) for v in existing.offering_hymn_verses) + ")")
    if existing.sermon_extra_refs:
        kept.append("추가 말씀 구절 (" + ", ".join(existing.sermon_extra_refs) + ")")
    if existing.announcement_photos:
        kept.append(f"교회소식 사진 ({len(existing.announcement_photos)}장)")
    kept += [_EDIT_LABELS[f] for f in edited if f in _EDIT_LABELS]
    return kept


def _refreshed_on_reassemble(
    existing: ServiceData, hymn_changed: bool, edited: list[str], input_changed: set[str]
) -> list[str]:
    """Labels for the sections a re-assemble would overwrite from the bulletin (#105).

    Bible verses always refresh when their input exists; the editable-parsed fields refresh only
    when the operator has NOT edited them. 봉헌 hymn slides re-download (reselecting every slide)
    only when the hymn number changed — an unchanged hymn keeps the operator's kept subset (#108).
    `edited` is existing.edited_fields minus `input_changed` — the edited sections whose inbox
    input changed, which refresh anyway and say that the edits will be replaced.
    """
    refreshed: list[str] = []
    if existing.call_to_worship_ref or existing.sermon_ref:
        refreshed.append("Bible verses (예배의 부름 · 말씀)")
    if existing.offering_hymn_number and (hymn_changed or not existing.offering_hymn_images):
        refreshed.append("봉헌 hymn slide images")
    for f in _EDITABLE_PARSED:
        if f in edited:
            continue
        if f in input_changed and f in existing.edited_fields:
            refreshed.append(_REFRESH_LABELS[f] + " — 새 입력 감지, 검토 편집 내용 대체")
            continue
        if f.startswith("offering_hymn_") and not existing.offering_hymn_number:
            continue  # no 봉헌 this week — don't list hymn number/title
        if f == "choir_song" and _choir_text() is None:
            continue  # no inbox text — carried over, not refreshed
        if f == "confession_song":
            if _confession_pick() is not None:
                refreshed.append("고백의 찬양 lyrics (라이브러리에서 선택)")
                continue
            if _confession_text() is not None:
                refreshed.append("고백의 찬양 lyrics (직접 입력한 가사에서 다시 파싱)")
                continue
            if _confession_path() is None:
                continue  # no inbox image/text — carried over, not refreshed
        refreshed.append(_REFRESH_LABELS[f])
    return refreshed

# Per-run assemble status, keyed by ISO service date. In-memory is enough: a single-process
# uvicorn on the Mac drives the whole run (status is lost on restart, which is acceptable).
_STATUS: dict[str, dict] = {}

# Per-run build status, keyed by ISO service date. Separate from _STATUS so a build doesn't
# clobber the assemble status the same date already carries.
_BUILD_STATUS: dict[str, dict] = {}

# Uploaded bulletin/sheet files land here — a fixed local dir under the git-ignored
# data/ tree (no env var: files arrive via the upload form, not an iCloud drop-folder).
# Tests monkeypatch this to a tmp dir.
INBOX_DIR = Path("data/inbox")

# Downloaded offering-hymn slide PNGs land under HYMN_DIR/<service_date>/hymn/ (git-ignored,
# alongside the run-store JSON). Tests monkeypatch this to a tmp dir.
HYMN_DIR = Path("data/runs")

# Custom 찬양 section labels the operator typed via 직접입력 (e.g. C1, C2), reused across weeks
# in the medley label dropdown. Flat JSON list, git-ignored. Tests monkeypatch this.
LABELS_FILE = Path("data/custom_labels.json")


def _version() -> str:
    """The promoted tag this install runs (e.g. v2026.11.29); a dev checkout shows tag-N-gSHA."""
    try:
        return subprocess.run(["git", "describe", "--tags", "--always", "--match", "v*"],
                              cwd=Path(__file__).parents[3], capture_output=True, text=True,
                              timeout=5, check=False).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


VERSION = _version()  # read once: an update only takes effect on restart anyway


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": VERSION}


# ── First-run setup (#283): ESV key, Keynote template, dependency check ──
# The key is written to .env and never returned or logged.

@app.get("/setup")
def setup_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "setup.html", headers={"Cache-Control": "no-store"})


@app.get("/setup/status")
def setup_status() -> dict:
    return {
        "esv_set": bool(os.environ.get("ESV_API_KEY")),
        "template": settings.selected_template(),
        "templates": settings.list_templates(),
        "deps": settings.dependencies(),
        "builds": {**cleanup.usage(), "keep_weeks": cleanup.keep_weeks()},
    }


@app.post("/setup/cleanup")
def setup_cleanup(payload: dict = Body(default={})) -> dict:
    """Optionally set how many weeks of builds to keep, then prune now."""
    if "keep_weeks" in payload:
        try:
            weeks = int(payload["keep_weeks"])
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="주 단위 숫자를 입력하세요")
        if not 1 <= weeks <= 520:
            raise HTTPException(status_code=400, detail="1~520 사이로 입력하세요")
        settings.set_env("KEEP_BUILD_WEEKS", str(weeks))
    result = cleanup.prune()
    return {**result, "builds": {**cleanup.usage(), "keep_weeks": cleanup.keep_weeks()}}


@app.post("/setup/esv")
def setup_esv(payload: dict = Body(...)) -> dict:
    key = str(payload.get("key", "")).strip()
    if not key:
        raise HTTPException(status_code=400, detail="키를 입력하세요")
    try:
        settings.set_env("ESV_API_KEY", key)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"saved": True}


@app.post("/setup/esv/test")
def setup_esv_test(payload: dict = Body(default={})) -> dict:
    """Look up John 3:16 with the typed key (or the saved one) and say plainly what happened."""
    key = str(payload.get("key", "")).strip() or os.environ.get("ESV_API_KEY", "")
    if not key:
        return {"ok": False, "message": "키가 없습니다"}
    try:
        r = httpx.get("https://api.esv.org/v3/passage/text/", params={"q": "John 3:16"},
                      headers={"Authorization": f"Token {key}"}, timeout=10)
    except httpx.HTTPError:
        return {"ok": False, "message": "ESV 서버에 연결할 수 없습니다 (인터넷 확인)"}
    if r.status_code in (401, 403):
        return {"ok": False, "message": "키가 올바르지 않습니다"}
    if not r.is_success:
        return {"ok": False, "message": f"ESV 오류 ({r.status_code})"}
    return {"ok": True, "message": "✓ " + r.json()["passages"][0].strip()[:60]}


@app.post("/setup/template")
def setup_template(payload: dict = Body(...)) -> dict:
    try:
        settings.choose_template(str(payload.get("name", "")))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"template": settings.selected_template()}


@app.post("/setup/template/upload")
def setup_template_upload(file: UploadFile = File(...)) -> dict:
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".key") as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp.flush()
        try:
            name = settings.add_template(Path(tmp.name), file.filename or "")
            settings.choose_template(name)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    return {"template": settings.selected_template()}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})


# Each required source has a dedicated upload slot (#109); slot identity is the reserved
# inbox filename: bulletin.pdf, confession.<ext>, sermonsong-<origname>, sheet-<origname>, choir.txt.
def _kind(name: str) -> str:
    if name == "bulletin.pdf":
        return "bulletin"
    if name.startswith("confession."):
        return "confession"
    if name.startswith(("sermonsong-", "sermonsong.")):  # "sermonsong.<ext>": pre-multi-song uploads
        return "sermonsong"
    if name.startswith("sheet-"):
        return "sheet"
    return "other"


@app.post("/upload/{kind}")
def upload(kind: str, files: list[UploadFile] = File(...)) -> dict:
    """Save uploads into the slot's reserved inbox name (#109).

    Single-file slots (bulletin, confession) replace the existing file; medley and 설교후 찬양
    sheets keep their original (sanitized) names behind a constant prefix so filename order is
    preserved.
    Called by the home page's fetch-on-select JS, so it returns JSON, not a page.
    """
    if kind not in ("bulletin", "sheets", "confession", "sermonsong"):
        raise HTTPException(status_code=400, detail="unknown upload slot")
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    for f in files[: None if kind in ("sheets", "sermonsong") else 1]:
        name = Path(f.filename or "").name  # strip any path components (e.g. ../)
        if not name:
            continue
        suffix = Path(name).suffix.lower()
        if kind == "bulletin":
            if suffix != ".pdf":
                raise HTTPException(status_code=400, detail="bulletin must be a PDF")
            name = "bulletin.pdf"
        elif kind == "confession":
            if suffix not in _IMAGE_SUFFIXES:
                raise HTTPException(status_code=400, detail="confession sheet must be an image")
            for old in INBOX_DIR.glob("confession.*"):  # replace — extension may change
                old.unlink()
            _confession_pick_file().unlink(missing_ok=True)  # image and library pick are exclusive
            name = f"confession{suffix}"
        elif kind == "sermonsong":
            if suffix not in _IMAGE_SUFFIXES:
                raise HTTPException(status_code=400, detail="설교후 찬양 sheet must be an image")
            (INBOX_DIR / "sermonsong.txt").unlink(missing_ok=True)  # images and text are exclusive
            name = f"sermonsong-{name}"
        else:
            if suffix not in _IMAGE_SUFFIXES:
                raise HTTPException(status_code=400, detail="sheets must be images")
            name = f"sheet-{name}"
        with (INBOX_DIR / name).open("wb") as out:
            shutil.copyfileobj(f.file, out)
        saved.append(name)
    return {"saved": saved}


@app.post("/inbox/choir")
def save_choir_text(body: dict = Body(...)) -> dict:
    """Write the 성가대 lyrics textarea into the inbox choir.txt (blank text clears it)."""
    text = body.get("text", "")
    target = INBOX_DIR / "choir.txt"
    if text.strip():
        INBOX_DIR.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return {"saved": True}
    if target.is_file():
        target.unlink()
    return {"saved": False}


@app.get("/inbox")
def inbox() -> dict:
    """Current inbox contents (filename + size + slot kind), plus the saved choir text.

    choir.txt is excluded from `files` — the home-page textarea is its UI.
    """
    if not INBOX_DIR.exists():
        return {
            "files": [], "choir_text": "", "confession_pick": "",
            "confession_text": "", "sermonsong_text": "",
        }
    # Sidecars have their own textarea/picker UI, not a file slot.
    _sidecars = {"choir.txt", "confession-pick.json", "confession.txt", "sermonsong.txt"}
    files = sorted(p for p in INBOX_DIR.iterdir() if p.is_file() and p.name not in _sidecars)
    pick = _confession_pick()
    return {
        "files": [{"name": p.name, "size": p.stat().st_size, "kind": _kind(p.name)} for p in files],
        "choir_text": _choir_text() or "",
        "confession_pick": pick.get("title", "") if pick else "",
        "confession_text": _confession_text() or "",
        "sermonsong_text": _sermon_song_text() or "",
    }


@app.delete("/inbox")
def clear_inbox() -> dict:
    """Empty the inbox (uploads + choir text) — the home page's new-week reset button.

    Past runs under data/runs/ are untouched; this only clears next week's input slots.
    """
    files = [p for p in INBOX_DIR.iterdir() if p.is_file()] if INBOX_DIR.exists() else []
    for p in files:
        p.unlink()
    return {"deleted": len(files)}


@app.delete("/inbox/{name}")
def delete_inbox_file(name: str) -> dict:
    """Remove one uploaded file, path-safe (same guard as /upload: name must have no path parts)."""
    if Path(name).name != name:
        raise HTTPException(status_code=400, detail="invalid filename")
    target = INBOX_DIR / name
    if not target.is_file():
        raise HTTPException(status_code=404, detail="not found")
    target.unlink()
    return {"deleted": name}


@app.get("/library/confession")
def list_confession_library() -> dict:
    """Saved 고백의 찬양 songs for the home picker (#issue): {slug, title, composer}."""
    return {"songs": library.list_songs()}


@app.post("/library/confession")
def save_confession_library(body: dict = Body(...)) -> dict:
    """Save a polished confession song to the cross-week library; return its slug + title."""
    try:
        slug = library.save_song(body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {"slug": slug, "title": body.get("title", "")}


@app.get("/library/worship")
def list_worship_library() -> dict:
    """Saved 찬양 / 설교후 찬양 songs (#204): {slug, title, composer}. Matched at assemble."""
    return {"songs": library.list_songs(library.WORSHIP_DIR)}


@app.post("/library/worship")
def save_worship_library(body: dict = Body(...)) -> dict:
    """Save an operator-confirmed worship song so later assembles reuse it before gasazip (#204)."""
    try:
        slug = library.save_song(body, library.WORSHIP_DIR)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {"slug": slug, "title": body.get("title", "")}


@app.post("/inbox/confession-pick")
def pick_confession(body: dict = Body(...)) -> dict:
    """Pick a saved library song as this week's 고백의 찬양 input (alternative to an image).

    Snapshots the full song into the inbox so assemble stays decoupled from the library, and
    removes any uploaded confession image — the two inputs are mutually exclusive.
    """
    song = library.load_song(body.get("slug", ""))
    if song is None:
        raise HTTPException(status_code=404, detail="song not in library")
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    for old in INBOX_DIR.glob("confession.*"):
        old.unlink()
    _confession_pick_file().write_text(json.dumps(song, ensure_ascii=False), encoding="utf-8")
    return {"title": song.get("title", "")}


@app.post("/inbox/confession-text")
def save_confession_text(body: dict = Body(...)) -> dict:
    """Write typed 고백의 찬양 lyrics into the inbox confession.txt — the text-input alternative
    to an image or a library pick (same title/composer/lyrics format as 성가대, #109).

    Non-empty text clears the uploaded image and library pick so the three confession inputs
    stay mutually exclusive (mirrors the image↔pick exclusivity); blank text clears the slot.
    """
    text = body.get("text", "")
    target = INBOX_DIR / "confession.txt"
    if text.strip():
        INBOX_DIR.mkdir(parents=True, exist_ok=True)
        for old in INBOX_DIR.glob("confession.*"):  # drop a competing uploaded image
            if old.suffix.lower() in _IMAGE_SUFFIXES:
                old.unlink()
        _confession_pick_file().unlink(missing_ok=True)
        target.write_text(text, encoding="utf-8")
        return {"saved": True}
    if target.is_file():
        target.unlink()
    return {"saved": False}


@app.post("/inbox/sermonsong-text")
def save_sermonsong_text(body: dict = Body(...)) -> dict:
    """Write typed 설교후 찬양 lyrics into the inbox sermonsong.txt — the text-input alternative
    to an uploaded sheet image (same title/composer/lyrics format as 성가대).

    Non-empty text clears competing uploaded images so the two inputs stay mutually exclusive;
    blank text clears the slot. Several songs are separated by a ``---`` line.
    """
    text = body.get("text", "")
    target = INBOX_DIR / "sermonsong.txt"
    if text.strip():
        INBOX_DIR.mkdir(parents=True, exist_ok=True)
        for old in _sermon_song_paths():  # drop competing uploaded images
            old.unlink()
        target.write_text(text, encoding="utf-8")
        return {"saved": True}
    if target.is_file():
        target.unlink()
    return {"saved": False}


@app.get("/api/labels")
def list_labels() -> dict:
    """Custom medley section labels the operator has saved (직접입력), for the label dropdown."""
    if not LABELS_FILE.exists():
        return {"labels": []}
    return {"labels": json.loads(LABELS_FILE.read_text(encoding="utf-8"))}


@app.post("/api/labels")
def add_label(body: dict = Body(...)) -> dict:
    """Remember a newly typed custom label so future runs can pick it from the dropdown."""
    label = (body.get("label") or "").strip()
    if not label:
        raise HTTPException(status_code=400, detail="empty label")
    labels = json.loads(LABELS_FILE.read_text(encoding="utf-8")) if LABELS_FILE.exists() else []
    if label not in labels:
        labels.append(label)
        LABELS_FILE.parent.mkdir(parents=True, exist_ok=True)
        LABELS_FILE.write_text(json.dumps(labels, ensure_ascii=False), encoding="utf-8")
    return {"labels": labels}


def _bulletin_path() -> Path | None:
    """The inbox bulletin PDF (fixed slot name), or None if none uploaded."""
    pdf = INBOX_DIR / "bulletin.pdf"
    return pdf if pdf.is_file() else None


def _sheet_paths() -> list[Path]:
    """Band lead-sheet images in the inbox, in filename order (medley page order)."""
    return sorted(p for p in INBOX_DIR.glob("sheet-*") if p.suffix.lower() in _IMAGE_SUFFIXES)


def _confession_path() -> Path | None:
    """The 고백의 찬양 sheet image in the inbox, or None if none uploaded."""
    imgs = sorted(p for p in INBOX_DIR.glob("confession.*") if p.suffix.lower() in _IMAGE_SUFFIXES)
    return imgs[0] if imgs else None


def _confession_pick_file() -> Path:
    """Path of the inbox sidecar holding a library-picked confession song (may not exist)."""
    return INBOX_DIR / "confession-pick.json"


def _confession_pick() -> dict | None:
    """The library song picked for this week (snapshotted into the inbox), or None."""
    f = _confession_pick_file()
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None


def _confession_text() -> str | None:
    """Typed 고백의 찬양 lyrics from the inbox (the text-input alternative to an image), or None."""
    target = INBOX_DIR / "confession.txt"
    if not target.is_file():
        return None
    text = target.read_text(encoding="utf-8")
    return text if text.strip() else None


def _sermon_song_paths() -> list[Path]:
    """설교후 찬양 sheet images in the inbox, in filename order (song order)."""
    return sorted(p for p in INBOX_DIR.glob("sermonsong*") if p.suffix.lower() in _IMAGE_SUFFIXES)


def _transcribe_sheets(paths: list[Path], steps: dict[str, float], tag: str) -> list:
    """Transcribe lead-sheet images in order into Songs, timing each under ``<step>_<tag>_<i>``."""
    songs: list = []
    for i, img in enumerate(paths):
        sheet_steps: dict[str, float] = {}
        result = lyrics_transcribe.transcribe(
            str(img), steps=sheet_steps, previous_lines=songs[-1].lines if songs else None
        )
        for song in result:
            # Page 2 of the previous song (#213), recognised by its lyrics already being in that
            # song's canonical text. Canonical lyrics hold every verse, so only the fragments are
            # kept — they sharpen that song's re-search scoring.
            if song.provenance.get("continuation") and songs:
                songs[-1].fragments += song.fragments
                merged = songs[-1].provenance.get("merged_sheets", 1)
                songs[-1].provenance["merged_sheets"] = merged + 1
                continue
            songs.append(song)
        for k, v in sheet_steps.items():
            steps[f"{k}_{tag}_{i}"] = v
    return songs


def _sermon_song_text() -> str | None:
    """Typed 설교후 찬양 lyrics from the inbox (the text-input alternative to an image), or None."""
    target = INBOX_DIR / "sermonsong.txt"
    if not target.is_file():
        return None
    text = target.read_text(encoding="utf-8")
    return text if text.strip() else None


def _choir_text() -> str | None:
    """The saved 성가대 lyrics text from the inbox, or None if absent/blank."""
    target = INBOX_DIR / "choir.txt"
    if not target.is_file():
        return None
    text = target.read_text(encoding="utf-8")
    return text if text.strip() else None


def _input_fingerprints() -> dict[str, str]:
    """Hash of each inbox-fed section's current inbox input ("" when it has none).

    Every input a section could use is hashed (not just the one that wins), by name and bytes in
    the order assemble reads them — so a new, removed, replaced or reordered sheet, or edited
    text, changes the hash.
    """
    def digest(paths: list[Path | None]) -> str:
        h = hashlib.sha256()
        present = [p for p in paths if p is not None and p.is_file()]
        for p in present:
            h.update(p.name.encode() + b"\0" + p.read_bytes() + b"\0")
        return h.hexdigest() if present else ""

    return {
        "worship_songs": digest(list(_sheet_paths())),
        "choir_song": digest([INBOX_DIR / "choir.txt"]),
        "confession_song": digest(
            [_confession_pick_file(), INBOX_DIR / "confession.txt", _confession_path()]
        ),
        "worship_after_sermon": digest([INBOX_DIR / "sermonsong.txt", *_sermon_song_paths()]),
    }


def _changed_inputs(existing: ServiceData, fresh: dict[str, str]) -> set[str]:
    """Sections whose inbox input differs from what the stored run was assembled from.

    A section with no input now is never "changed", so removing a file never wipes edits. A run
    saved before fingerprints existed has none stored, so any present input counts as changed.
    """
    return {f for f, fp in fresh.items() if fp and fp != existing.input_fingerprints.get(f)}


def _drop_stale_suggestions(service_date: str, keys: set[str]) -> None:
    """Remove /prep-week suggestions (#209) for song sections rebuilt from new input — they
    describe the old sheets and would offer the wrong songs in review."""
    doc = lyrics_suggest.load_sidecar(service_date)
    if not doc or not keys & doc.keys():
        return
    for k in keys:
        doc.pop(k, None)
    lyrics_suggest.sidecar_path(service_date).write_text(
        json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _assemble_async(service_date: str) -> None:
    """Run the long read-only steps (transcribe + verses) and update the run + status.

    FastAPI runs this in a threadpool after the response is sent. Failures are caught
    and recorded in `_STATUS` so the page reports them instead of the worker crashing.
    """
    logger = obs.configure_logging()
    t0 = time.monotonic()
    steps: dict[str, float] = {}
    try:
        data = store.load(service_date)
        warnings: list[str] = []  # missing-slot / best-effort failures; joined into the status

        _STATUS[service_date] = {"status": "running", "step": "transcribe", "error": None}
        # Skip re-transcription if the operator already hand-edited the medley (#105) — a
        # re-assemble must not clobber their line-break/order fixes.
        if "worship_songs" not in data.edited_fields:
            if not _sheet_paths():
                warnings.append("no 찬양 sheet images in inbox — medley not transcribed")
            songs = _transcribe_sheets(_sheet_paths(), steps, "sheet")
            data.worship_songs = [asdict(s) for s in songs]

        # 고백의 찬양 (#109): one of three inputs — a library-picked song (snapshotted in the
        # inbox) or typed lyrics are used as-is (no OCR, parsed like 성가대); otherwise transcribe
        # its dedicated sheet image. Best-effort like the hymn below — a transcription hiccup must
        # not discard the rest of the assemble.
        if "confession_song" not in data.edited_fields:
            pick = _confession_pick()
            text = _confession_text()
            img = _confession_path()
            if pick is not None:
                pick.pop("provenance", None)  # library song is trustworthy; show no badge (#200)
                data.confession_song = pick
            elif text is not None:
                data.confession_song = asdict(parse_choir_text(text))
            elif img is None:
                warnings.append("no 고백의 찬양 input (image, text, or library pick) in inbox")
            else:
                try:
                    confession_steps: dict[str, float] = {}
                    confession = lyrics_transcribe.transcribe(str(img), steps=confession_steps)
                    for k, v in confession_steps.items():
                        steps[f"{k}_confession"] = v
                    if confession:
                        data.confession_song = asdict(confession[0])
                    else:
                        warnings.append("고백의 찬양 transcription found no lyrics")
                except Exception:  # best-effort, surface as a warning
                    logger.exception("고백의 찬양 transcription failed for %s", service_date)
                    warnings.append("고백의 찬양 transcription failed — edit it in review")

        # 설교후 찬양: optional worship songs after the sermon — typed lyrics (parsed like 성가대,
        # no OCR; songs split on a `---` line) or sheet images, transcribed like the medley (one
        # song per sheet, a song's page 2 folds into it). Absent input just leaves the section
        # empty (the whole section is optional), so no warning. Best-effort like the confession.
        if "worship_after_sermon" not in data.edited_fields:
            text = _sermon_song_text()
            imgs = _sermon_song_paths()
            if text is not None:
                data.worship_after_sermon = [
                    asdict(parse_choir_text(t)) for t in re.split(r"\n-{3,}\n", text) if t.strip()
                ]
            elif imgs:
                try:
                    result = _transcribe_sheets(imgs, steps, "sermonsong")
                    if result:
                        data.worship_after_sermon = [asdict(s) for s in result]
                    else:
                        warnings.append("설교후 찬양 transcription found no lyrics")
                except Exception:  # best-effort, surface as a warning
                    logger.exception("설교후 찬양 transcription failed for %s", service_date)
                    warnings.append("설교후 찬양 transcription failed — edit it in review")

        # 성가대 (#109): parsed from the home-page choir text saved into the inbox.
        if "choir_song" not in data.edited_fields:
            text = _choir_text()
            if text is None:
                warnings.append("no 성가대 choir lyrics text in inbox")
            else:
                data.choir_song = asdict(parse_choir_text(text))

        _STATUS[service_date] = {"status": "running", "step": "verses", "error": None}
        tb = time.monotonic()
        if data.call_to_worship_ref:
            data.call_to_worship_passage = [asdict(v) for v in verses.lookup_verses(data.call_to_worship_ref)]
        if data.sermon_ref:
            data.sermon_passage = [asdict(v) for v in verses.lookup_verses(data.sermon_ref)]
        steps["bible"] = round(time.monotonic() - tb, 1)

        # Best-effort: a failed/forbidden hymn download must not discard the transcribe/verses
        # work above. On failure we record a warning and leave offering_hymn_images empty so
        # the operator can add the hymn manually.
        _STATUS[service_date] = {"status": "running", "step": "hymn", "error": None}
        th = time.monotonic()
        # Skip the fetch when a kept slide subset is already present (re-assemble carried the
        # operator's #108 selection over) — re-fetching would reselect every slide.
        if data.offering_hymn_number and not data.offering_hymn_images:
            try:
                hymn_dir = HYMN_DIR / service_date / "hymn"
                pngs = hymn.fetch_hymn_slides(data.offering_hymn_number, hymn_dir)
                data.offering_hymn_images = [str(p) for p in pngs]
                # Same hymn again in the ProPresenter design, into a subdirectory beside the
                # no-bg pages (#179). The review UI and the Keynote build never look at it;
                # propresenter.build swaps each kept page for its sibling here by filename.
                # Its own best-effort try, so a failure here keeps the no-bg pages we just got.
                try:
                    hymn.fetch_hymn_slides(
                        data.offering_hymn_number, hymn_dir / hymn.PRO_DESIGN,
                        design=hymn.PRO_DESIGN,
                    )
                except Exception:
                    logger.exception(
                        "Hymn %s fetch failed for design %s (%s) — .pro falls back to no-bg",
                        data.offering_hymn_number, hymn.PRO_DESIGN, service_date,
                    )
            except Exception:  # download is best-effort, surface as a warning
                logger.exception(
                    "Hymn fetch failed for %s (hymn %s)", service_date, data.offering_hymn_number
                )
                warnings.append(f"hymn {data.offering_hymn_number} download failed — add it manually")
        steps["hymn"] = round(time.monotonic() - th, 1)

        store.save(service_date, data)
        total = round(time.monotonic() - t0, 1)
        _STATUS[service_date] = {
            "status": "done",
            "step": None,
            "error": None,
            "warning": "\n".join(warnings) or None,
            "seconds": total,
            "steps": steps,
        }
        obs.write_run_record(service_date, "assemble", True, total, steps)
        logger.info("Assembled run for %s (%d song(s)) in %.1fs", service_date, len(data.worship_songs), total)
    except Exception as e:  # surface to the page, don't crash the worker
        logger.exception("Assemble failed for %s", service_date)
        total = round(time.monotonic() - t0, 1)
        _STATUS[service_date] = {"status": "error", "step": None, "error": repr(e), "seconds": total, "steps": steps}
        obs.write_run_record(service_date, "assemble", False, total, steps, repr(e))


@app.post("/assemble")
def assemble(background_tasks: BackgroundTasks, confirm: bool = False) -> dict:
    """Parse the inbox bulletin (fast, sync) then kick off transcribe + verses async.

    Parsing runs in-request so a missing bulletin / undetectable date fails immediately
    and we can return the detected service date as the poll key.

    Re-assembling a date that already has a run is destructive (#105): the fresh parse would
    wipe review edits. We warn first (return needs_confirm) unless `confirm`, then merge —
    preserving hymn verse picks, any operator-edited parsed fields, and carrying over
    choir/confession (refreshed from the inbox only when unedited and the input exists).
    """
    pdf = _bulletin_path()
    if pdf is None:
        raise HTTPException(status_code=400, detail="no bulletin (PDF) in inbox")

    data = parse.parse(str(pdf))
    try:
        service_date = parse.to_iso_date(data.date)
    except ValueError:
        raise HTTPException(status_code=400, detail="could not detect service date in bulletin")

    existing = store.load(service_date) if store.exists(service_date) else None
    # Whether the 봉헌 hymn changed vs the stored run — the freshly parsed number differs from
    # what the stored slides were fetched for (including an operator-edited number, which the
    # merge below restores). Drives whether the operator's kept slide subset survives or gets
    # re-fetched fresh (below and in _refreshed). (data.offering_hymn_number is the fresh parse
    # here, pre-merge.)
    hymn_changed = existing is not None and data.offering_hymn_number != existing.offering_hymn_number
    # New/changed inbox input (sheets, typed lyrics, a library pick) for a section supersedes the
    # operator's edits of it: that section drops out of the edited set and is rebuilt.
    fingerprints = _input_fingerprints()
    input_changed = _changed_inputs(existing, fingerprints) if existing is not None else set()
    edited = [f for f in existing.edited_fields if f not in input_changed] if existing else []
    if existing is not None and not confirm:
        return {
            "service_date": service_date,
            "needs_confirm": True,
            "kept": _kept_on_reassemble(existing, edited),
            "refresh": _refreshed_on_reassemble(existing, hymn_changed, edited, input_changed),
        }
    data.input_fingerprints = fingerprints
    if existing is not None:
        _drop_stale_suggestions(service_date, input_changed)
        data.edited_fields = edited
        # Carry over choir/confession as the baseline; _assemble_async refreshes them from the
        # inbox only when unedited and the inbox input exists.
        data.choir_song = existing.choir_song
        data.confession_song = existing.confession_song
        data.offering_hymn_verses = existing.offering_hymn_verses
        data.sermon_extra_refs = existing.sermon_extra_refs
        data.sermon_extra_passages = existing.sermon_extra_passages
        data.announcement_photos = existing.announcement_photos
        data.announcement_photos_after = existing.announcement_photos_after
        # Preserve the operator's kept 봉헌 slide subset (#108) unless the hymn changed; leaving
        # it non-empty makes _assemble_async skip the re-fetch that would reselect all slides.
        if not hymn_changed:
            data.offering_hymn_images = existing.offering_hymn_images
        for f in edited:  # preserve operator-edited parsed fields
            setattr(data, f, getattr(existing, f))

    store.save(service_date, data)
    _STATUS[service_date] = {"status": "running", "step": "transcribe", "error": None}
    background_tasks.add_task(_assemble_async, service_date)
    return {"service_date": service_date, "status_url": f"/assemble/{service_date}/status"}


@app.get("/assemble/{service_date}/status")
def assemble_status(service_date: str) -> dict:
    try:
        store.path_for(service_date)  # validate the date shape
    except ValueError:
        raise HTTPException(status_code=400, detail="service_date must be YYYY-MM-DD")
    return _STATUS.get(service_date, {"status": "unknown"})


# ── Review / edit the assembled run ───────────────────────────────────────────


@app.get("/review/{service_date}")
def review(service_date: str) -> FileResponse:
    # no-store: a phone holding a cached review.html silently loses whatever UI shipped
    # since — a stale copy hid the #213 재검색 button on an unresolved song. The page is a
    # few KB on a tailnet; correctness beats the round trip.
    return FileResponse(STATIC_DIR / "review.html", headers={"Cache-Control": "no-store"})


@app.get("/history")
def history() -> FileResponse:
    return FileResponse(STATIC_DIR / "runs.html", headers={"Cache-Control": "no-store"})


@app.get("/perf")
def perf_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "perf.html", headers={"Cache-Control": "no-store"})


@app.get("/api/perf")
def perf_data() -> dict:
    """All run records from logs/runs.jsonl, newest first, for the performance dashboard."""
    runs_file = obs.LOG_DIR / "runs.jsonl"
    if not runs_file.is_file():
        return {"runs": []}
    records = []
    with runs_file.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    records.reverse()
    return {"runs": records}


@app.get("/runs")
def list_runs() -> dict:
    """Assembled runs by service date, newest first, for the home page to link to review.

    `pdfs` lists the dates whose built draft PDF still exists on disk (#102), so /history can
    show a persistent download link — the post-build link in review is in-memory only and is
    lost on reload.
    """
    if not store.RUNS_DIR.exists():
        return {"runs": [], "pdfs": []}
    runs = sorted(  # skip <date>.suggest.json sidecars (#209)
        (p.stem for p in store.RUNS_DIR.glob("*.json") if "." not in p.stem), reverse=True
    )
    pdfs = [d for d in runs if Path(f"data/drafts/draft-{d}.pdf").is_file()]
    return {"runs": runs, "pdfs": pdfs}


@app.get("/runs/{service_date}")
def get_run(service_date: str) -> dict:
    """Return the assembled run JSON for the review page to render."""
    try:
        store.path_for(service_date)  # validate the date shape
    except ValueError:
        raise HTTPException(status_code=400, detail="service_date must be YYYY-MM-DD")
    try:
        return asdict(store.load(service_date))
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="no run for that date")


@app.put("/runs/{service_date}")
def put_run(service_date: str, body: dict = Body(...)) -> dict:
    """Persist the operator's edits (full-object replace; the page round-trips the whole run)."""
    try:
        store.path_for(service_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="service_date must be YYYY-MM-DD")
    known = {f.name for f in fields(ServiceData)}
    existing = store.load(service_date) if store.exists(service_date) else None
    data = ServiceData(**{k: v for k, v in body.items() if k in known})
    data.offering_hymn_verses = [int(v) for v in data.offering_hymn_verses]
    # The photo list is owned by the /photos endpoints (files live on disk beside it); a page
    # holding a stale copy must not resurrect deleted photos. Only the placement is editable here.
    data.announcement_photos = existing.announcement_photos if existing else []
    data.input_fingerprints = existing.input_fingerprints if existing else {}  # set by assemble
    data.announcement_photos_after = max(0, int(data.announcement_photos_after or 0))
    # The single-song sections seed an empty V1 card in review; an untouched section must read as
    # "no content" (title-less, no lyrics) so it isn't built and isn't flagged as an edit (#105).
    def _blank(song: dict) -> bool:
        return not song.get("title") and not any((ln or "").strip() for ln in song.get("lines", []))

    if _blank(data.confession_song):
        data.confession_song = {}
    data.worship_after_sermon = [s for s in data.worship_after_sermon if not _blank(s)]
    # Extra sermon refs (#114) are looked up on save, not at build: a typo'd ref fails here
    # with a visible warning instead of a minute into the Keynote build, and the review page
    # can preview the verses. Only changed refs, or ones whose last lookup failed, hit the
    # network; a failed lookup stores an empty passage (build skips it) and the save still succeeds.
    warnings: list[str] = []
    # Operator-typed refs: trim, and collapse stray spaces around ':' and '-' ("시 4: 15-20" →
    # "시 4:15-20") so parse_ref accepts them and the slide label shows the clean form.
    data.sermon_extra_refs = [
        re.sub(r"\s*([:-])\s*", r"\1", r.strip()) for r in data.sermon_extra_refs if r.strip()
    ]
    # The 말씀 title/ref are editable too (a wrapped bulletin cell can mangle them): a changed ref
    # re-looks-up the main passage here, same as the extra refs below.
    data.sermon_title = data.sermon_title.strip()
    data.sermon_ref = re.sub(r"\s*([:-])\s*", r"\1", data.sermon_ref.strip())
    if data.sermon_ref != (existing.sermon_ref if existing else "") or not data.sermon_passage:
        data.sermon_passage = []
        if data.sermon_ref:
            try:
                data.sermon_passage = [asdict(v) for v in verses.lookup_verses(data.sermon_ref)]
            except Exception:  # noqa: BLE001 - bad ref or lookup hiccup; keep the other edits
                warnings.append(f"말씀 구절 '{data.sermon_ref}' 조회 실패 — 확인 후 다시 저장")
    if data.sermon_extra_refs != (existing.sermon_extra_refs if existing else []) or not all(
        data.sermon_extra_passages
    ):
        data.sermon_extra_passages = []
        for ref in data.sermon_extra_refs:
            try:
                data.sermon_extra_passages.append([asdict(v) for v in verses.lookup_verses(ref)])
            except Exception:  # noqa: BLE001 - bad ref or lookup hiccup; keep the other edits
                data.sermon_extra_passages.append([])
                warnings.append(f"추가 말씀 구절 '{ref}' 조회 실패 — 확인 후 다시 저장")
    # Record which parsed/transcribed fields the operator actually changed, so a later
    # re-assemble preserves them instead of re-deriving them (#105). The pure-human fields
    # (offering_hymn_verses, sermon_extra_*) are always preserved, so they aren't tracked.
    edited = set(existing.edited_fields) if existing else set()
    if existing:
        edited |= {f for f in _EDITABLE_PARSED if getattr(data, f) != getattr(existing, f)}
    data.edited_fields = sorted(edited)
    store.save(service_date, data)
    return {"saved": service_date, "warnings": warnings} if warnings else {"saved": service_date}


def _song_by_ref(data: ServiceData, ref: str) -> dict | None:
    """Resolve a review song reference to its stored dict — mirrors review.html's songByRef.

    ``ref`` is a numeric string index into the 찬양 medley, "confession", or "sermonsong:<i>" for
    the i-th 설교후 찬양. Returns None when the ref doesn't resolve to a present song.
    """
    if ref == "confession":
        return data.confession_song or None
    songs, i = data.worship_songs, ref
    if ref.startswith("sermonsong:"):
        songs, i = data.worship_after_sermon, ref.removeprefix("sermonsong:")
    try:
        return songs[int(i)] or None
    except (ValueError, IndexError):
        return None


@app.post("/runs/{service_date}/research")
def research_song(service_date: str, body: dict = Body(...)) -> dict:
    """Re-run the gasazip lookup for one song from an operator-corrected title (#203).

    Scores candidates against the song's stored OCR fragments (persisted at assemble) and
    returns the top matches for the operator to pick from — the HITL fix when the automatic
    lookup landed on the wrong song. Read-only: the pick is applied via /research/apply + PUT.
    """
    ref, title = str(body.get("ref", "")), (body.get("title") or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="title is required")
    try:
        data = store.load(service_date)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="no run for that date")
    song = _song_by_ref(data, ref)
    if song is None:
        raise HTTPException(status_code=404, detail="unknown song ref")
    fragments = song.get("fragments", [])
    try:
        cands = lyrics_online.search_scored(title, fragments)
    except httpx.HTTPError:
        return {"candidates": [], "error": "가사집 검색 실패 — 잠시 후 다시 시도하세요"}
    return {
        # scored=False means this song predates fragment persistence (or was typed) — the match %s
        # are meaningless, so the UI hides them and the operator picks by lyric preview. A re-assemble
        # re-transcribes the song and stores its fragments, restoring the match scores.
        "scored": bool(fragments),
        "candidates": [lyrics_online.candidate_dict(c) for c in cands],
    }


@app.post("/runs/{service_date}/research/apply")
def apply_research(service_date: str, body: dict = Body(...)) -> dict:
    """Fetch a chosen gasazip candidate's lyrics and rebreak them like assemble does (#203).

    Pure transform — the client sets the song's lines/provenance in the run object and persists
    via PUT /runs (matching the existing edit flow). Rebreaking only the picked candidate avoids
    the wasted work of rebreaking every candidate in /research.
    """
    song_id = str(body.get("song_id", "")).strip()
    if not song_id:
        raise HTTPException(status_code=400, detail="song_id is required")
    cand = lyrics_online.Candidate(
        song_id=song_id, title=(body.get("title") or ""), artist=(body.get("artist") or "")
    )
    try:
        cand.lines = lyrics_online.fetch_lyrics(song_id)
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="가사집 가사 조회 실패")
    lyrics_online._strip_header(cand)
    lines = linebreak.rebreak(cand.lines)
    # Suggest section cards + arrangement from the fresh canonical text (#206), exactly
    # like the assemble-time gasazip path; `lines` stays the flattened mirror.
    suggestion = lyrics_sections.suggest(lines)
    if suggestion:
        secs, arrangement = suggestion
        return {"lines": lyrics_sections.flatten(secs), "sections": secs, "arrangement": arrangement}
    return {"lines": lines, "sections": [], "arrangement": ""}


@app.get("/runs/{service_date}/suggest")
def get_suggestions(service_date: str) -> dict:
    """The ``/prep-week`` sidecar (#209): Claude's per-song lyric and 교회소식 suggestions, or ``{}``.

    Read-only — review offers each one behind an apply button; applying edits the in-page run
    and the operator saves as usual. Kept out of the run file because every PUT replaces it.
    """
    try:
        return lyrics_suggest.load_sidecar(service_date) or {}
    except ValueError:
        raise HTTPException(status_code=400, detail="service_date must be YYYY-MM-DD")


@app.get("/runs/{service_date}/hymn")
def list_hymn_slides(service_date: str) -> dict:
    """List every downloaded 봉헌 hymn PNG (slide order) for the review grid (#84/#108).

    Paths match how _assemble_async stores them (str(HYMN_DIR/<date>/hymn/<name>)) so the
    client can membership-check them against the kept offering_hymn_images list.
    """
    try:
        store.path_for(service_date)  # validate the date shape
    except ValueError:
        raise HTTPException(status_code=400, detail="service_date must be YYYY-MM-DD")
    hymn_dir = HYMN_DIR / service_date / "hymn"
    if not hymn_dir.is_dir():
        return {"images": []}
    # pdftoppm zero-pads page numbers (slide-01…slide-10), so sort by page number, not name.
    pngs = sorted((p for p in hymn_dir.iterdir() if p.suffix.lower() == ".png"),
                  key=lambda p: int(p.stem.split("-")[-1]))
    # Per-page verse labels (parallel to images) from the PPTX's structure; best-effort.
    labels: list = []
    try:
        pptx = next(hymn_dir.glob("hymn-*.pptx"), None)
        if pptx:
            labels = hymn.verse_labels(pptx)
    except Exception:  # noqa: BLE001
        labels = []  # unreadable PPTX → unlabeled cards, never a broken review page
    if len(labels) != len(pngs):
        labels = [None] * len(pngs)
    return {"images": [str(p) for p in pngs], "labels": labels}


@app.get("/runs/{service_date}/hymn/{name}")
def get_hymn_slide(service_date: str, name: str) -> FileResponse:
    """Serve one hymn PNG for the review thumbnail grid, path-safe (mirrors /inbox guards)."""
    try:
        store.path_for(service_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="service_date must be YYYY-MM-DD")
    if Path(name).name != name:
        raise HTTPException(status_code=400, detail="invalid filename")
    target = HYMN_DIR / service_date / "hymn" / name
    if not target.is_file():
        raise HTTPException(status_code=404, detail="not found")
    return FileResponse(target)


# ── 교회소식 photos ──────────────────────────────────────────────────────────
# Uploaded in review, shrunk on arrival (photos.downscale_photo) and stored beside the run's other
# generated files. The ordered list lives on ServiceData.announcement_photos and is managed only
# by these endpoints (PUT /runs keeps it as stored). The Keynote build lays them out as collage
# slides. Limits follow the #153 upload-hardening intent: type (must decode), size, count.
_MAX_PHOTO_BYTES = 30 * 1024 * 1024
_MAX_PHOTOS = 18


def _announce_dir(service_date: str) -> Path:
    return HYMN_DIR / service_date / "announce"


def _run_or_404(service_date: str) -> ServiceData:
    try:
        store.path_for(service_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="service_date must be YYYY-MM-DD")
    if not store.exists(service_date):
        raise HTTPException(status_code=404, detail="no run for that date")
    return store.load(service_date)


def _photo_state(data: ServiceData) -> dict:
    return {"photos": data.announcement_photos, "after": data.announcement_photos_after}


@app.post("/runs/{service_date}/photos")
def upload_photos(service_date: str, files: list[UploadFile] = File(...)) -> dict:
    """Add 교회소식 photos to the run: each is validated, shrunk to a JPEG and appended in order."""
    data = _run_or_404(service_date)
    if len(data.announcement_photos) + len(files) > _MAX_PHOTOS:
        raise HTTPException(status_code=400, detail=f"사진은 최대 {_MAX_PHOTOS}장까지 가능합니다")
    out_dir = _announce_dir(service_date)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = int(time.time() * 1000)
    added: list[dict] = []
    try:
        for i, f in enumerate(files):
            raw = f.file.read(_MAX_PHOTO_BYTES + 1)
            if len(raw) > _MAX_PHOTO_BYTES:
                raise HTTPException(status_code=400, detail="사진 한 장이 30MB를 넘습니다")
            # Server-chosen name: nothing from the client's filename reaches the filesystem.
            dest = out_dir / f"photo-{stamp}-{i}.jpg"
            try:
                w, h = photos.downscale_photo(io.BytesIO(raw), dest)
            except ValueError:
                raise HTTPException(status_code=400, detail="이미지 파일이 아닙니다")
            added.append({"path": str(dest), "w": w, "h": h})
    except HTTPException:
        for a in added:  # all-or-nothing: don't leave half a batch on disk
            Path(a["path"]).unlink(missing_ok=True)
        raise
    data.announcement_photos = data.announcement_photos + added
    store.save(service_date, data)
    return _photo_state(data)


@app.get("/runs/{service_date}/photos/{name}")
def get_photo(service_date: str, name: str) -> FileResponse:
    """Serve one stored photo for the review thumbnails, path-safe (mirrors the hymn guard)."""
    try:
        store.path_for(service_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="service_date must be YYYY-MM-DD")
    if Path(name).name != name:
        raise HTTPException(status_code=400, detail="invalid filename")
    target = _announce_dir(service_date) / name
    if not target.is_file():
        raise HTTPException(status_code=404, detail="not found")
    return FileResponse(target)


@app.delete("/runs/{service_date}/photos/{name}")
def delete_photo(service_date: str, name: str) -> dict:
    """Remove one photo (file and list entry)."""
    data = _run_or_404(service_date)
    if Path(name).name != name:
        raise HTTPException(status_code=400, detail="invalid filename")
    keep = [p for p in data.announcement_photos if Path(p["path"]).name != name]
    if len(keep) == len(data.announcement_photos):
        raise HTTPException(status_code=404, detail="not found")
    (_announce_dir(service_date) / name).unlink(missing_ok=True)
    data.announcement_photos = keep
    store.save(service_date, data)
    return _photo_state(data)


@app.put("/runs/{service_date}/photos/order")
def reorder_photos(service_date: str, body: dict = Body(...)) -> dict:
    """Reorder photos: `order` is the full list of stored file names in the new order."""
    data = _run_or_404(service_date)
    by_name = {Path(p["path"]).name: p for p in data.announcement_photos}
    order = body.get("order", [])
    if sorted(order) != sorted(by_name):
        raise HTTPException(status_code=400, detail="order must list every photo exactly once")
    data.announcement_photos = [by_name[n] for n in order]
    store.save(service_date, data)
    return _photo_state(data)


@app.get("/runs/{service_date}/draft.pdf")
def draft_pdf(service_date: str) -> FileResponse:
    """Serve the built draft's PDF preview for inline review on the phone (#23)."""
    try:
        store.path_for(service_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="service_date must be YYYY-MM-DD")
    pdf = Path(f"data/drafts/draft-{service_date}.pdf").resolve()
    if not pdf.is_file():
        raise HTTPException(status_code=404, detail="not built yet")
    return FileResponse(pdf, media_type="application/pdf")


# ── Build (Generate) ─────────────────────────────────────────────────────────


def _build_async(service_date: str, target: str) -> None:
    """Build the draft from the reviewed run with the chosen builder, then open it on the Mac.

    FastAPI runs this in a threadpool after the response is sent. The Keynote build is slow
    (~60–90s, real Keynote) and local_only, so it must not block the phone's request; the .pro
    build is a fast in-process serialize but shares this path for one status contract.
    Failures are caught and recorded in `_BUILD_STATUS` so the page reports them.
    After a Keynote build, export a PDF of the still-open draft (#23) so the phone can preview
    the rendered slides inline — the browser can't render a .key and the file is Mac-local.
    A .probundle has no such preview (nothing is open to export from), so it gets none (#180).
    """
    logger = obs.configure_logging()
    t0 = time.monotonic()
    try:
        skipped = pipeline.songs_missing_lyrics(store.load(service_date))
        path = pipeline.run(service_date, target)
        # Export the PDF preview from the still-open draft (#23). Best-effort: the build already
        # succeeded, so a failed export shouldn't flip the status to error — just no preview link.
        pdf_url = None
        shrunk = []
        if target == "keynote":
            # 교회소식 items auto-fit shrank — the page lists them so the operator can shorten
            # an item (elders read these) rather than accept the smaller font.
            fit = pipeline.fit_path(path)
            if fit.exists():
                shrunk = json.loads(fit.read_text())
            try:
                keynote_build.export_pdf(str(Path(path).with_suffix(".pdf")))
                pdf_url = f"/runs/{service_date}/draft.pdf"
            except Exception:  # preview is optional; the deck itself is the deliverable
                logger.exception("PDF preview export failed for %s", service_date)
        # Open the draft on the Mac (operator is at the machine) — Keynote opens the .key,
        # ProPresenter imports the .probundle. Best-effort: the build already succeeded, so a
        # failed `open` shouldn't flip the status to error.
        subprocess.run(["open", path], check=False)
        total = round(time.monotonic() - t0, 1)
        _BUILD_STATUS[service_date] = {
            "status": "done", "target": target, "path": path, "pdf": pdf_url,
            "announce_shrunk": shrunk, "skipped_songs": skipped, "error": None, "seconds": total,
        }
        logger.info("Built %s draft for %s at %s in %.1fs", target, service_date, path, total)
    except Exception as e:  # surface to the page, don't crash the worker
        logger.exception("Build failed for %s", service_date)
        _BUILD_STATUS[service_date] = {"status": "error", "target": target, "path": None, "error": repr(e), "seconds": round(time.monotonic() - t0, 1)}


@app.post("/runs/{service_date}/build")
def build_run(service_date: str, background_tasks: BackgroundTasks, target: str = "keynote") -> dict:
    """Kick off a build for an assembled+reviewed run; poll the status_url for the path.

    `target` picks the builder behind the review page's two buttons (#180): `keynote` writes the
    draft .key (the fallback that still runs the service), `pro` writes the ProPresenter
    .probundle. Both read the same reviewed run — only the build phase differs.
    """
    if target not in ("keynote", "pro"):
        raise HTTPException(status_code=400, detail="target must be 'keynote' or 'pro'")
    try:
        store.path_for(service_date)  # validate the date shape
    except ValueError:
        raise HTTPException(status_code=400, detail="service_date must be YYYY-MM-DD")
    if not store.exists(service_date):
        raise HTTPException(status_code=404, detail="no run for that date")
    # Songs still without lyrics (a gasazip miss, #213; a blank ＋ 곡, #231) don't block the
    # build: pipeline.run leaves them out and the finished status names them.
    _BUILD_STATUS[service_date] = {"status": "running", "target": target, "path": None, "error": None}
    background_tasks.add_task(_build_async, service_date, target)
    return {"service_date": service_date, "status_url": f"/runs/{service_date}/build/status"}


@app.post("/runs/{service_date}/open")
def open_draft(service_date: str, target: str = "keynote") -> dict:
    """Open the built deck on this Mac: the .key in Keynote, or reveal the .probundle in Finder (#274).

    The server and the browser share one Mac in the local app, so this just runs `open` / `open -R`.
    """
    if target not in ("keynote", "pro"):
        raise HTTPException(status_code=400, detail="target must be 'keynote' or 'pro'")
    try:
        store.path_for(service_date)  # validate the date shape
    except ValueError:
        raise HTTPException(status_code=400, detail="service_date must be YYYY-MM-DD")
    ext = "key" if target == "keynote" else "probundle"
    deck = Path(f"data/drafts/draft-{service_date}.{ext}")
    if not deck.exists():
        raise HTTPException(status_code=404, detail="no built deck for that date")
    cmd = ["open", str(deck)] if target == "keynote" else ["open", "-R", str(deck)]
    subprocess.run(cmd, check=False)
    return {"opened": str(deck)}


@app.get("/runs/{service_date}/build/status")
def build_status(service_date: str) -> dict:
    try:
        store.path_for(service_date)  # validate the date shape
    except ValueError:
        raise HTTPException(status_code=400, detail="service_date must be YYYY-MM-DD")
    return _BUILD_STATUS.get(service_date, {"status": "unknown"})
