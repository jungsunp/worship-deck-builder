"""scripts/ensure_deps.sh: installs only missing Homebrew tools, never hangs or fails startup.

Runs a copy of the script against a fake `brew`/`osascript` on a PATH without Homebrew, so no real
package is installed and no real dialog opens.
"""

import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "ensure_deps.sh"
HAS_LIBREOFFICE_APP = Path("/Applications/LibreOffice.app").is_dir()  # can't be faked away
TOOL = {"poppler": "pdftoppm", "protobuf": "protoc", "libreoffice": "soffice"}


@pytest.fixture
def env(tmp_path):
    (tmp_path / "install" / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPT, tmp_path / "install" / "scripts")
    bin_ = tmp_path / "bin"; bin_.mkdir()
    return tmp_path, bin_


def exe(path: Path, body: str):
    path.write_text("#!/bin/bash\n" + body); path.chmod(0o755)


def fake_brew(tmp, bin_, fail=False):  # /bin/bash is 3.2 on macOS: no associative arrays
    cases = " ".join(f"{k}) t={v};;" for k, v in TOOL.items())
    exe(bin_ / "brew", f'echo "$*" >> {tmp}/brew.calls\n' + ("exit 1\n" if fail else
        f'case "${{@: -1}}" in {cases} esac; printf "#!/bin/sh\\n" > "{bin_}/$t"; chmod +x "{bin_}/$t"\n'))


def run(tmp, bin_, *args, expect=""):
    exe(bin_ / "osascript", f'echo "$*" >> {tmp}/alerts\n')
    r = subprocess.run(["bash", str(tmp / "install" / "scripts" / "ensure_deps.sh"), *args],
                       env={**os.environ, "PATH": f"{bin_}:/usr/bin:/bin"}, capture_output=True, text=True, check=False,
                       timeout=30)
    assert r.returncode == 0, r.stderr
    for _ in range(50):  # alerts are backgrounded
        if expect in ((tmp / "alerts").read_text() if (tmp / "alerts").exists() else ""): break
        time.sleep(0.1)
    read = lambda n: (tmp / n).read_text() if (tmp / n).exists() else ""
    log = tmp / "install" / "logs" / "update.log"
    return read("brew.calls"), read("alerts"), log.read_text() if log.exists() else r.stdout


def test_nothing_missing_never_calls_brew(env):
    tmp, bin_ = env
    for t in TOOL.values():
        exe(bin_ / t, "")
    fake_brew(tmp, bin_)
    calls, alerts, _ = run(tmp, bin_, "--app")
    assert calls == "" and alerts == ""


def test_installs_only_missing_tools_without_brew_update(env):
    tmp, bin_ = env
    exe(bin_ / "soffice", "")
    fake_brew(tmp, bin_)
    calls, alerts, log = run(tmp, bin_, "--app", expect="설치하고")
    assert calls.splitlines() == ["install poppler", "install protobuf"]
    assert (bin_ / "pdftoppm").exists() and "installed poppler" in log
    assert "설치하고 있습니다" in alerts and "실패" not in alerts


def test_brew_missing_is_logged_and_told_in_korean(env):
    tmp, bin_ = env
    _, alerts, log = run(tmp, bin_, "--app", expect="Homebrew")
    assert "Homebrew is not installed" in log and "Homebrew가 설치되어 있지 않습니다" in alerts
    assert ("LibreOffice" in log) != HAS_LIBREOFFICE_APP


def test_failed_install_is_logged_and_told(env):
    tmp, bin_ = env
    exe(bin_ / "soffice", "")
    fake_brew(tmp, bin_, fail=True)
    _, alerts, log = run(tmp, bin_, "--app", expect="실패")
    assert "brew install poppler FAILED" in log and "설치에 실패했습니다: poppler,protobuf" in alerts


def test_installer_mode_prints_and_never_alerts(env):
    tmp, bin_ = env
    exe(bin_ / "soffice", "")
    fake_brew(tmp, bin_)
    _, alerts, out = run(tmp, bin_)
    assert "installing poppler" in out and alerts == ""
    assert not (tmp / "install" / "logs").exists()
