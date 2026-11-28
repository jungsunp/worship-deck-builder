"""First-run setup (#283): .env writing, template choice, endpoints."""

import stat
import zipfile

import pytest
from fastapi.testclient import TestClient

from worship_deck import settings
from worship_deck.web import app as app_module

client = TestClient(app_module.app)


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(settings, "TEMPLATES_DIR", tmp_path / "templates")
    monkeypatch.delenv("ESV_API_KEY", raising=False)
    monkeypatch.delenv("TEMPLATE_KEY", raising=False)
    return tmp_path


def _key(path):
    path.parent.mkdir(exist_ok=True, parents=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Index/Document.iwa", "x")
    return path


def test_set_env_replaces_line_keeps_others_and_is_mode_600(home):
    (home / ".env").write_text("A=1\nESV_API_KEY=old\nB=2\n")
    settings.set_env("ESV_API_KEY", "new")
    assert (home / ".env").read_text() == "A=1\nESV_API_KEY=new\nB=2\n"
    assert stat.S_IMODE((home / ".env").stat().st_mode) == 0o600


def test_esv_save_never_echoes_the_key(home):
    assert client.get("/setup/status").json()["esv_set"] is False
    assert client.post("/setup/esv", json={"key": "  secret123  "}).status_code == 200
    status = client.get("/setup/status")
    assert status.json()["esv_set"] is True
    assert "secret123" not in status.text
    assert "ESV_API_KEY=secret123" in (home / ".env").read_text()
    assert client.post("/setup/esv", json={"key": " "}).status_code == 400


def test_esv_test_reports_plain_errors(home, monkeypatch):
    class R:
        def __init__(self, code): self.status_code = code; self.is_success = code < 300
        def json(self): return {"passages": ["For God so loved the world"]}
    monkeypatch.setattr(app_module.httpx, "get", lambda *a, **k: R(401))
    assert client.post("/setup/esv/test", json={"key": "bad"}).json()["ok"] is False
    monkeypatch.setattr(app_module.httpx, "get", lambda *a, **k: R(200))
    assert client.post("/setup/esv/test", json={"key": "good"}).json()["ok"] is True


def test_template_defaults_to_master_and_dropdown_switches(home):
    _key(home / "templates/master.key")
    _key(home / "templates/fall/maple.key")
    st = client.get("/setup/status").json()
    assert st["template"] == "master.key" and st["templates"] == ["fall/maple.key", "master.key"]
    assert client.post("/setup/template", json={"name": "fall/maple.key"}).status_code == 200
    assert settings.template_path() == (home / "templates/fall/maple.key").resolve()
    assert client.post("/setup/template", json={"name": "../evil.key"}).status_code == 400


def test_template_upload_validates_and_selects(home):
    bad = client.post("/setup/template/upload", files={"file": ("x.key", b"not a zip")})
    assert bad.status_code == 400
    src = _key(home / "src.key")
    ok = client.post("/setup/template/upload", files={"file": ("seasonal.key", src.read_bytes())})
    assert ok.status_code == 200 and ok.json()["template"] == "seasonal.key"


def test_no_template_means_none(home):
    assert settings.template_path() is None
