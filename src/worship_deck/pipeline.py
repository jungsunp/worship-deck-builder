"""End-to-end orchestrator: inbox -> structured service data -> rendered slides -> draft deck.

Wiring for the weekly run. Each step lives in its own module so it can be built and
tested independently. Human review happens in the web app between `assemble` and `build`.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import obs, settings, store
from .keynote import build as keynote_build

DRAFTS_DIR = Path("data/drafts")


def fit_path(draft: str) -> Path:
    """The Keynote draft's sidecar listing the 교회소식 items auto-fit shrank (keynote build())."""
    return Path(draft).with_suffix(".fit.json")


def has_lyrics(song: dict) -> bool:
    """Whether a Song-as-dict has at least one non-blank lyric line."""
    return any(ln.strip() for ln in song.get("lines", []))


def songs_missing_lyrics(data) -> list[str]:
    """Where each lyric-less 찬양 / 설교후 찬양 song sits, e.g. "찬양 4번째 곡 (제목 없음)".

    `run` leaves these out of the deck; the review page lists them after the build so a blank
    ＋ 곡 or an unresolved gasazip miss is easy to find.
    """
    out = []
    for label, songs in (("찬양", data.worship_songs), ("설교후 찬양", data.worship_after_sermon)):
        for i, s in enumerate(songs, 1):
            if not has_lyrics(s):
                out.append(f"{label} {i}번째 곡 ({s.get('title') or '제목 없음'})")
    return out


def run(service_date: str, target: str = "keynote") -> str:
    """Build a draft deck from the reviewed run store; return the written path (#29, #180).

    The "build" phase of the two-phase, web-driven run: parse + transcribe + verses happen at
    assemble time and the operator's edits are persisted to the per-run store, so this step just
    loads the reviewed `ServiceData` and drives the chosen builder. `target` picks it:

    * `keynote` — drive Keynote from `master.key` to data/drafts/draft-<date>.key (the fallback
      that still runs the service; unchanged).
    * `pro` — serialize a ground-up ProPresenter deck and pack it with its media into
      data/drafts/draft-<date>.probundle, the single file the operator imports (#236).

    Wrapped in `obs.run_record` so timing/failures are logged and pushed to the phone; the `.pro`
    run records its own phase, since a ~2s serialize and a ~90s Keynote build share no trend.

    Raises:
        ValueError: on an unknown `target`.
        FileNotFoundError: if no run has been assembled for `service_date`.
        RuntimeError: if TEMPLATE_KEY is unset, or a Keynote script fails (not on a Mac, etc.).
    """
    if target not in ("keynote", "pro"):
        raise ValueError(f"unknown build target {target!r} — expected 'keynote' or 'pro'")
    logger = obs.configure_logging()
    with obs.run_record(service_date, phase="build" if target == "keynote" else "build_pro") as timer:
        logger.info("Starting %s deck build for %s", target, service_date)
        data = store.load(service_date)
        # A song with no lyric lines (a gasazip miss never resolved, a ＋ 곡 left blank) would
        # only build blank slides — leave it out rather than refuse the build. The web app
        # names the skipped songs (`songs_missing_lyrics`) next to the finished build.
        data.worship_songs = [s for s in data.worship_songs if has_lyrics(s)]
        data.worship_after_sermon = [s for s in data.worship_after_sermon if has_lyrics(s)]
        DRAFTS_DIR.mkdir(parents=True, exist_ok=True)
        # Absolute path: Keynote's `save ... in (POSIX file ...)` throws -609 on a relative path.
        out = str((DRAFTS_DIR / f"draft-{service_date}").resolve())

        if target == "pro":
            # Imported here, not at module scope: the propresenter package needs the generated
            # protobuf bindings (scripts/gen_proto.sh), which are git-ignored and absent on CI —
            # a top-level import would break every test that touches the pipeline or the web app.
            from .propresenter import build as pro_build
            from .propresenter import bundle

            pro = f"{out}.pro"
            _, build_steps = pro_build.build(data, pro)
            timer.merge(build_steps)
            # A bare .pro references its media by absolute path, so it only opens on this Mac.
            # The bundle is the deliverable; the loose .pro would only be a second file to
            # confuse the operator (and ProPresenter caches one it has already read).
            packed = bundle.write_bundle(pro)
            Path(pro).unlink()
            return str(packed)

        tpl = settings.template_path()
        if tpl is None:
            raise RuntimeError("Keynote 템플릿이 없습니다 — 설정 페이지(/setup)에서 .key 파일을 선택하세요.")
        path, build_steps, shrunk = keynote_build.build(data, str(tpl), f"{out}.key")
        timer.merge(build_steps)
        # Which 교회소식 items auto-fit shrank, next to the draft for the review page (fit_path).
        fit_path(path).write_text(json.dumps(shrunk))
        return path
