"""First-run setup (#283): the ESV key, the Keynote template choice, and the dependency check.

Values live in `.env` (mode 600) and in `os.environ`, so a change applies to the running server
without a restart. The key is never logged or returned by any endpoint.
"""

from __future__ import annotations

import os
import shutil
import zipfile
from pathlib import Path

ENV_FILE = Path(".env")
TEMPLATES_DIR = Path("templates")
DEFAULT_TEMPLATE = "master.key"


def set_env(name: str, value: str) -> None:
    """Write NAME=value into .env (replacing an existing line), chmod 600, and update os.environ."""
    if "\n" in value or "\r" in value:
        raise ValueError("value must be a single line")
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
    new = f"{name}={value}"
    for i, line in enumerate(lines):
        if line.startswith(f"{name}="):
            lines[i] = new
            break
    else:
        lines.append(new)
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ENV_FILE.chmod(0o600)
    os.environ[name] = value


def list_templates() -> list[str]:
    """Every .key under templates/, as paths relative to it (e.g. 'master.key', 'x/y.key')."""
    if not TEMPLATES_DIR.is_dir():
        return []
    return sorted(str(p.relative_to(TEMPLATES_DIR)) for p in TEMPLATES_DIR.rglob("*.key") if p.is_file())


def template_path() -> Path | None:
    """The Keynote template to build from: TEMPLATE_KEY if it points at a file, else templates/master.key."""
    env = os.environ.get("TEMPLATE_KEY", "").strip()
    if env:
        p = Path(env).expanduser()
        if not p.is_absolute() and not p.exists():
            p = TEMPLATES_DIR / env  # a bare name chosen on the setup page
        if p.is_file():
            return p.resolve()
    default = TEMPLATES_DIR / DEFAULT_TEMPLATE
    return default.resolve() if default.is_file() else None


def selected_template() -> str | None:
    p = template_path()
    if p is None:
        return None
    try:
        return str(p.relative_to(TEMPLATES_DIR.resolve()))
    except ValueError:
        return str(p)


def choose_template(name: str) -> None:
    if name not in list_templates():
        raise ValueError("unknown template")
    set_env("TEMPLATE_KEY", f"templates/{name}")


def is_keynote_file(path: Path) -> bool:
    """A Keynote deck is a zip with Index/Document.iwa; reject anything else."""
    try:
        with zipfile.ZipFile(path) as z:
            return any(n.startswith("Index/") for n in z.namelist())
    except (zipfile.BadZipFile, OSError):
        return False


def add_template(src: Path, filename: str) -> str:
    """Copy an uploaded .key into templates/ after checking it is a Keynote deck."""
    name = Path(filename).name
    if not name.lower().endswith(".key") or name.startswith("."):
        raise ValueError("파일은 .key 형식이어야 합니다")
    if not is_keynote_file(src):
        raise ValueError("Keynote 파일로 열 수 없습니다 (.key를 Finder에서 직접 복사한 파일이어야 해요)")
    TEMPLATES_DIR.mkdir(exist_ok=True)
    shutil.copyfile(src, TEMPLATES_DIR / name)
    return name


def dependencies() -> list[dict]:
    """Software the app needs, each with a one-line fix (same list the installer's self-check prints)."""
    def has(cmd: str) -> bool:
        return shutil.which(cmd) is not None or shutil.which(cmd, path="/opt/homebrew/bin:/usr/local/bin") is not None

    def pb_ok() -> bool:
        try:
            import worship_deck.propresenter.pb.presentation_pb2  # noqa: F401
            return True
        except ImportError:
            return False

    rows = [
        ("swift", "Xcode Command Line Tools (swift)", has("swift"), "터미널에서 xcode-select --install 실행"),
        ("soffice", "LibreOffice (봉헌 찬송가 슬라이드)",
         has("soffice") or Path("/Applications/LibreOffice.app").is_dir(), "설치 프로그램을 다시 실행하세요"),
        ("pdftoppm", "poppler (pdftoppm)", has("pdftoppm"), "설치 프로그램을 다시 실행하세요"),
        ("protoc", "ProPresenter 덱 지원 (protobuf)", pb_ok(), "설치 프로그램을 다시 실행하세요"),
        ("keynote", "Keynote", Path("/Applications/Keynote.app").is_dir(), "App Store에서 Keynote 설치"),
        ("propresenter", "ProPresenter", Path("/Applications/ProPresenter.app").is_dir(),
         ".probundle을 열 때만 필요합니다"),
    ]
    return [{"id": i, "label": label, "ok": ok, "fix": fix} for i, label, ok, fix in rows]
