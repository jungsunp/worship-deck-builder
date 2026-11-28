"""Pruning old weekly builds (drafts only; runs and other files untouched)."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from worship_deck import cleanup, settings
from worship_deck.web import app as app_module

TODAY = date(2026, 11, 28)


@pytest.fixture
def drafts(tmp_path):
    d = tmp_path / "drafts"
    d.mkdir()
    return d


def _make(d, names):
    for n in names:
        (d / n).write_text("x" * 10)


def test_prunes_only_old_weekly_builds_and_keeps_newest(drafts):
    _make(drafts, [
        "draft-2026-01-04.key", "draft-2026-01-04.pdf", "draft-2026-01-04.fit.json",  # old: go
        "draft-2026-11-08.key", "draft-2026-11-15.key", "draft-2026-11-22.key",
        "draft-2026-11-29.probundle",                                                  # recent: stay
        "draft-eyeball.key", "thanksgiving-2026-11-22.key", "notes.txt",               # not weekly: stay
    ])
    out = cleanup.prune(weeks=8, today=TODAY, drafts=drafts)
    assert sorted(out["deleted"]) == ["draft-2026-01-04.fit.json", "draft-2026-01-04.key", "draft-2026-01-04.pdf"]
    assert out["bytes_freed"] == 30
    assert sorted(p.name for p in drafts.iterdir()) == [
        "draft-2026-11-08.key", "draft-2026-11-15.key", "draft-2026-11-22.key",
        "draft-2026-11-29.probundle", "draft-eyeball.key", "notes.txt", "thanksgiving-2026-11-22.key"]


def test_newest_four_dates_survive_even_when_old(drafts):
    # the app was unused for months: the newest 4 weeks of builds are still kept
    _make(drafts, [f"draft-2026-0{m}-01.key" for m in range(1, 7)])
    out = cleanup.prune(weeks=8, today=TODAY, drafts=drafts)
    assert len(out["deleted"]) == 2
    assert min(p.name for p in drafts.iterdir()) == "draft-2026-03-01.key"


def test_missing_dir_is_fine(tmp_path):
    assert cleanup.prune(drafts=tmp_path / "nope")["deleted"] == []


def test_setup_endpoint_sets_weeks_and_prunes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(cleanup, "DRAFTS_DIR", tmp_path / "drafts")
    monkeypatch.delenv("KEEP_BUILD_WEEKS", raising=False)
    (tmp_path / "drafts").mkdir()
    _make(tmp_path / "drafts", [f"draft-2020-01-0{i}.key" for i in range(1, 8)])
    client = TestClient(app_module.app)
    assert client.post("/setup/cleanup", json={"keep_weeks": 0}).status_code == 400
    r = client.post("/setup/cleanup", json={"keep_weeks": 4})
    assert r.status_code == 200 and len(r.json()["deleted"]) == 3  # newest 4 dates protected
    assert r.json()["builds"]["keep_weeks"] == 4
    assert "KEEP_BUILD_WEEKS=4" in (tmp_path / ".env").read_text()
