"""Tests for worship_deck.lyrics.suggest — /prep-week spec → review sidecar (#209).

CI-safe: httpx.get is mocked (no respx — see docs/gotchas.md) with a minimal gasazip song page.
The songs are the 2026-11-08 dry run's (data/research, git-ignored), whose misses these pin:
four verses with one identical opener must stay four cards, and "Cx4 - Cx2(목소리)" is six C's.
"""

from __future__ import annotations

import json

import httpx
import pytest

from worship_deck import store
from worship_deck.lyrics import online
from worship_deck.lyrics import suggest as S
from worship_deck.parse import ServiceData

# 주의 자녀로 산다는 것은 — every verse opens with the same line; gasazip prints C after V2 and V4.
_JANYEO = [
    "주의 자녀로 산다는 것은", "불 가운데로 걸어가는 것",
    "그 속에서 신실하게 날 지키시는", "그 손길을 경험하는 것",
    "주의 자녀로 산다는 것은", "바다 위로 걸어가는 것",
    "내 온몸을 덮쳐오는 폭풍 속에서", "잠잠히 주 바라보는 것",
    "때론 불 가운데 휩싸일 때도", "폭풍 가운데 무너질 때도",
    "주님 내 곁에 함께 하시네", "가장 가까이에 함께 하시네",
    "주의 자녀로 산다는 것은", "나도 그들을 용납하는 것",
    "나를 위해 달리신 십자가 사랑", "그 사랑으로 살아가는 것",
    "주의 자녀로 산다는 것은", "주님과 함께 동행하는 것",
    "주께서 지신 십자가 기꺼이 지고", "주와 함께 걸어가는 것",
    "때론 불 가운데 휩싸일 때도", "폭풍 가운데 무너질 때도",
    "주님 내 곁에 함께 하시네", "가장 가까이에 함께 하시네",
]

# 보라 너희는 두려워 말고 — credits line first, then V1 PC C with the chorus printed twice.
_BORA = [
    "보라 너희는 두려워 말고 - 어노인팅",
    "보라 너희는 두려워 말고", "보라 너희를 인도한 나를",
    "너희를 치던 적은 어디 있느냐", "너희를 억누르던 원수는 어디 있느냐",
    "보라 하나님 구원을", "보라 하나님 능력을",
    "너희를 위해서 싸우시는", "주의 손을 보라",
    "보라 하나님 구원을", "보라 하나님 능력을",
    "너희를 위해서 싸우시는", "주의 손을 보라",
]

_PAGES = {"100": _JANYEO, "200": _BORA}


class _FakeResponse:
    def __init__(self, text: str) -> None:
        self.text = text

    def raise_for_status(self) -> None:
        pass


@pytest.fixture(autouse=True)
def _gasazip(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Serve _PAGES as gasazip song pages; no throttle, no cache leaking across tests."""
    monkeypatch.setattr(online, "_THROTTLE_S", 0.0)
    online._lyrics_cache.clear()
    calls: list[str] = []

    def get(url: str, **kw: object) -> _FakeResponse:
        calls.append(url)
        body = "<br />\n".join(_PAGES[url.rsplit("/", 1)[1]])
        return _FakeResponse(f'<div id="gasa-desktop" class="x">{body}</div>')

    monkeypatch.setattr(httpx, "get", get)
    return calls


def test_identical_verse_openers_stay_separate_verses() -> None:
    """The dry-run miss: V1+V2 merged and V4 labeled B. Anchors scan forward in spec order, so
    the same opener four times lands on four successive verses; a repeated C is a boundary."""
    lines = S.canonical_lines("100")
    opener = "주의 자녀로 산다는 것은"
    cards, warnings = S.map_sections(lines, [
        {"label": "V1", "at": opener},
        {"label": "V2", "at": opener},
        {"label": "C", "at": "때론 불 가운데 휩싸일"},
        {"label": "V3", "at": opener},
        {"label": "V4", "at": opener},
        {"label": "C", "at": "때론 불 가운데"},
    ])
    assert warnings == []
    assert [c["label"] for c in cards] == ["V1", "V2", "C", "V3", "V4"]
    assert cards[1]["lines"][1] == "바다 위로 걸어가는 것"
    assert cards[4]["lines"] == _JANYEO[16:20]
    assert all(len(c["lines"]) == 4 for c in cards)


def test_sheet_spelling_still_anchors() -> None:
    """Anchors are as read off the sheet: note-split spacing doesn't matter."""
    lines = S.canonical_lines("100")
    assert S.locate(lines, "나 도 그 들 을 용 납 하 는") == (13, 1.0)
    assert S.locate(lines, 13) == (13, 1.0)  # a canonical line number is taken as-is
    assert S.locate(lines, 99) == (-1, 0.0)


def test_credits_before_first_anchor_dropped() -> None:
    lines = S.canonical_lines("200")
    cards, warnings = S.map_sections(lines, [
        {"label": "V1", "at": "보라 너희는 두려워 말고 보라 너희를"},
        {"label": "PC", "at": "너희를 치던 적은"},
        {"label": "C", "at": "보라 하나님 구원을"},
    ])
    assert warnings == ["C: C의 첫 두 줄이 구간 안에 있음 — end로 자르거나 구간을 나누세요"]
    assert cards[0]["lines"] == _BORA[1:3]  # the "제목 - 가수" credit line isn't a lyric
    assert cards[2]["lines"] == _BORA[5:]  # printed twice is kept (warned): `end` cuts a repeat


def test_hymn_page_furniture_stripped(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verse numbers and {후렴} markers are page furniture, not slide text."""
    _PAGES["300"] = ["1.죄에서 자유를 얻게함은", "{후렴}", "2 육체의 정욕을", "{후렴}주의 보혈 능력있도다"]
    try:
        assert S.canonical_lines("300") == [
            "죄에서 자유를 얻게함은", "", "육체의 정욕을", "주의 보혈 능력있도다"]
    finally:
        del _PAGES["300"]


def test_end_anchor_cuts_section() -> None:
    lines = S.canonical_lines("200")
    cards, _ = S.map_sections(lines, [{"label": "C", "at": "보라 하나님 구원을", "end": "보라 하나님 능력을"}])
    assert cards == [{"label": "C", "lines": _BORA[5:7]}]


def test_unmatched_anchor_warns() -> None:
    lines = S.canonical_lines("200")
    _, warnings = S.map_sections(lines, [
        {"label": "V1", "at": "보라 너희는 두려워 말고"},
        {"label": "B", "at": "전혀 없는 가사 문장입니다"},
    ])
    assert warnings and warnings[0].startswith("B:")


def test_sheet_repeats_expand_and_unknown_labels_warn() -> None:
    """Dry-run song 3: 'Cx4 - Cx2(목소리)' is the chorus six times; labels match case-insensitively."""
    cards = [{"label": "V1", "lines": ["a"]}, {"label": "C", "lines": ["b"]}]
    assert S.expand_arrangement("Cx4 - Cx2(목소리)", cards) == ("C C C C C C", [])
    arr, warnings = S.expand_arrangement("v1 C×2 TAG", cards)
    assert arr == "V1 C C" and warnings == ["진행 순서에 없는 구간 라벨: TAG"]
    assert S.expand_arrangement("", cards)[1] == ["진행 순서가 비어 있음"]


def test_apply_spec_writes_sidecar_and_leaves_run_alone(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(store, "RUNS_DIR", tmp_path / "runs")
    run = ServiceData(worship_songs=[
        {"title": "주의 자녀 로", "lines": [],  # OCR's guess at the title
         "provenance": {"source": "gasazip", "song_id": "100", "artist": "GIFTED"}},
        {"title": "", "lines": [], "provenance": {"source": "ocr"}},
    ])
    store.save("2026-11-08", run)
    before = store.path_for("2026-11-08").read_text(encoding="utf-8")
    opener = "주의 자녀로 산다는 것은"
    doc = S.apply_spec("2026-11-08", {"worship_songs": [
        {"ref": 0, "song_id": "100", "title": "주의 자녀로 산다는 것은", "sheets": ["003", "004"],
         "sections": [{"label": "V1", "at": opener}, {"label": "V2", "at": opener},
                      {"label": "C", "at": "때론 불 가운데", "end": "가장 가까이에"}],
         "arrangement": "V1 V2 Cx2", "marks": "V1 - V2 - Cx2"},
        {"ref": 1, "continuation_of": 0, "note": "intro strip only"},
    ]})
    assert store.path_for("2026-11-08").read_text(encoding="utf-8") == before
    saved = json.loads(S.sidecar_path("2026-11-08").read_text(encoding="utf-8"))
    assert saved == doc and S.load_sidecar("2026-11-08") == doc
    song, cont = doc["worship_songs"]
    assert song["title"] == "주의 자녀로 산다는 것은" and song["artist"] == "GIFTED"
    assert song["arrangement"] == "V1 V2 C C" and song["warnings"] == []
    assert song["lines"][4] == "" and song["run_title"] == "주의 자녀 로"
    assert cont == {"ref": 1, "run_title": "", "continuation_of": 0, "note": "intro strip only"}


def test_apply_spec_covers_sermonsongs(tmp_path, monkeypatch) -> None:
    """설교후 찬양 sheets are read like the medley; their refs index worship_after_sermon."""
    monkeypatch.setattr(store, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(S, "canonical_lines", lambda *a: ["가", "나", "", "다"])
    store.save("2026-11-15", ServiceData(worship_after_sermon=[
        {"title": "첫 곡", "provenance": {}}, {"title": "둘째 곡", "provenance": {}},
    ]))
    doc = S.apply_spec("2026-11-15", {"worship_after_sermon": [
        {"ref": 1, "song_id": "7", "title": "둘째 곡",
         "sections": [{"label": "V", "at": 0}, {"label": "C", "at": 3}], "arrangement": "V Cx2"},
    ]})
    assert doc["worship_songs"] == []
    (rec,) = doc["worship_after_sermon"]
    assert rec["ref"] == 1 and rec["run_title"] == "둘째 곡" and rec["arrangement"] == "V C C"
    with pytest.raises(ValueError):
        S.apply_spec("2026-11-15", {"worship_after_sermon": [{"ref": 2, "song_id": "7"}]})


def test_apply_spec_covers_confession(tmp_path, monkeypatch) -> None:
    """고백의 찬양 is one song dict in the run; its suggestion is a one-entry list with ref 0."""
    monkeypatch.setattr(store, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(S, "canonical_lines", lambda *a: ["가", "나", "", "다"])
    spec = {"confession_song": [
        {"ref": 0, "song_id": "7", "title": "하늘 소망",
         "sections": [{"label": "V", "at": 0}, {"label": "C", "at": 3}], "arrangement": "V C"},
    ]}
    store.save("2027-01-03", ServiceData(confession_song={"title": "하늘 소", "provenance": {}}))
    (rec,) = S.apply_spec("2027-01-03", spec)["confession_song"]
    assert rec["run_title"] == "하늘 소" and rec["title"] == "하늘 소망" and rec["arrangement"] == "V C"
    store.save("2027-01-10", ServiceData())  # OCR got nothing from the sheet: still suggestible
    (rec,) = S.apply_spec("2027-01-10", spec)["confession_song"]
    assert rec["run_title"] == ""
    # a spec without it clears an earlier suggestion
    assert S.apply_spec("2027-01-10", {})["confession_song"] == []


def test_layout_moves_breaks_but_never_words(monkeypatch) -> None:
    monkeypatch.setattr(S, "canonical_lines", lambda *a: ["당신은 영광의 왕 당신은 평강의 왕", "당신은 정의의", "아들."])
    spec = {"ref": 0, "song_id": "7", "title": "곡", "sections": [{"label": "V", "at": 0}], "arrangement": "V"}
    rec = S.build_song(spec, {})
    assert rec["warnings"] == ["V: 구절 중간에서 끊긴 줄 — 당신은 영광의 왕 당신은 평강의 왕 / 당신은 정의의",
                               "V: 한두 단어만 남은 줄 — 아들."]
    good = ["당신은 영광의 왕", "당신은 평강의 왕", "", "당신은 정의의 아들"]
    rec = S.build_song({**spec, "layout": {"v": good}}, {})
    assert rec["sections"] == [{"label": "V", "lines": good}] and rec["warnings"] == []
    # changed words: refused, the canonical lines stay
    rec = S.build_song({**spec, "layout": {"V": ["당신은 사랑의 왕"], "B": ["가"]}}, {})
    assert rec["sections"][0]["lines"][2] == "아들."
    assert "V: layout의 가사가 원문과 달라 적용하지 않음" in rec["warnings"]
    assert "layout에 없는 구간 라벨: B" in rec["warnings"]


def test_layout_on_a_library_song() -> None:
    run = {"title": "곡", "provenance": {"source": "library"},
           "sections": [{"label": "C", "lines": ["주 나의 사랑 나의", "왕"]}]}
    rec = S.build_song({"ref": 0, "arrangement": "Cx2", "layout": {"C": ["주 나의 사랑", "나의 왕"]}}, run)
    assert rec["lines"] == ["주 나의 사랑", "나의 왕"] and rec["arrangement"] == "C C"
    assert rec["warnings"] == ["C: 한두 단어만 남은 줄 — 주 나의 사랑 / 나의 왕"]


def test_cli_refs_pick_the_section(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(store, "RUNS_DIR", tmp_path / "runs")
    store.save("2027-01-03", ServiceData(
        worship_songs=[{"title": "a"}], worship_after_sermon=[{"title": "b"}], confession_song={"title": "c"},
    ))
    got = [songs[i]["title"] for songs, i in (S._run_songs("2027-01-03", r) for r in ("0", "s0", "c0"))]
    assert got == ["a", "b", "c"]
    with pytest.raises(ValueError):
        S._run_songs("2027-01-03", "x0")


def test_missing_title_warns(monkeypatch) -> None:
    """Without the sheet's title, review would keep OCR's misread one — say so."""
    monkeypatch.setattr(S, "canonical_lines", lambda *a: ["가나다라", "마바사아"])
    rec = S.build_song({"ref": 0, "song_id": "100", "sections": [{"label": "V1", "at": 0}],
                        "arrangement": "V1"}, {"title": "괴 난 밤", "provenance": {}})
    assert rec["title"] == "" and rec["warnings"] == ["제목 없음 — spec에 악보의 곡 제목(title)을 넣으세요"]


def test_apply_spec_rejects_bad_ref(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(store, "RUNS_DIR", tmp_path / "runs")
    store.save("2026-11-08", ServiceData())
    with pytest.raises(ValueError):
        S.apply_spec("2026-11-08", {"worship_songs": [{"ref": 0, "song_id": "100"}]})


def test_library_song_needs_only_the_play_order(monkeypatch) -> None:
    """A library hit (#204) already has this song's confirmed cards: no song_id, no anchors, no network."""
    monkeypatch.setattr(httpx, "get", lambda *a, **kw: pytest.fail("no network for a library song"))
    run_song = {
        "title": "곡", "provenance": {"source": "library", "slug": "곡"},
        "sections": [{"label": "V1", "lines": ["가나다라"]}, {"label": "C", "lines": ["마바사아"]}],
    }
    rec = S.build_song({"ref": 0, "arrangement": "V1 Cx2 TAG", "marks": "V1 - Cx2"}, run_song)
    assert rec["arrangement"] == "V1 C C" and rec["lines"] == ["가나다라", "", "마바사아"]
    assert [c["label"] for c in rec["sections"]] == ["V1", "C"] and "song_id" not in rec
    assert rec["warnings"] == ["진행 순서에 없는 구간 라벨: TAG"]
    # No arrangement given → a note-only record, nothing for review to apply.
    assert "sections" not in S.build_song({"ref": 0, "note": "?"}, run_song)
    # A non-library song without a song_id stays note-only too.
    assert "sections" not in S.build_song({"ref": 0, "arrangement": "V1"}, {"title": "x", "provenance": {}})
