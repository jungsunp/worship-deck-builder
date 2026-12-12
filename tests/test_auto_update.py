"""scripts/auto_update.sh: installs following `release` fast-forward; everything else is left alone."""

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "auto_update.sh"


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
                          cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def pair(tmp_path):
    origin = tmp_path / "origin"; origin.mkdir()
    git(origin, "init", "-q", "-b", "release")
    (origin / "scripts").mkdir()
    shutil.copy(SCRIPT, origin / "scripts" / "auto_update.sh")
    (origin / "f.txt").write_text("1")
    git(origin, "add", "-A"); git(origin, "commit", "-qm", "one")
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(origin), str(clone))
    return origin, clone


def update(clone):
    subprocess.run(["bash", str(clone / "scripts" / "auto_update.sh")], check=True)


def publish(origin):
    (origin / "f.txt").write_text("2")
    git(origin, "commit", "-qam", "two")


def test_fast_forwards_a_release_install(pair):
    origin, clone = pair
    publish(origin)
    update(clone)
    assert (clone / "f.txt").read_text() == "2"


def test_leaves_local_edits_and_data_alone(pair):
    origin, clone = pair
    (clone / "data").mkdir(); (clone / "data" / "x").write_text("mine")
    (clone / ".env").write_text("K=1")
    publish(origin)
    update(clone)
    assert (clone / "data" / "x").read_text() == "mine" and (clone / ".env").read_text() == "K=1"
    (clone / "f.txt").write_text("edited")
    (origin / "f.txt").write_text("3"); git(origin, "commit", "-qam", "three")
    update(clone)
    assert (clone / "f.txt").read_text() == "edited"  # dirty tree: skipped


def test_other_branches_are_not_updated(pair):
    origin, clone = pair
    git(clone, "checkout", "-q", "-b", "dev")
    publish(origin)
    update(clone)
    assert (clone / "f.txt").read_text() == "1"


def test_ensure_deps_runs_on_every_start_with_the_updated_list(pair):
    origin, clone = pair
    stub = origin / "scripts" / "ensure_deps.sh"
    stub.write_text('echo "$1 $(cat f.txt)" >> deps.ran\n')
    git(origin, "add", "-A"); git(origin, "commit", "-qm", "deps")
    update(clone)  # fetches the stub itself, then runs it
    publish(origin)
    update(clone)
    update(clone)  # no new release: still checked (retries a failed install)
    assert (clone / "deps.ran").read_text().splitlines() == ["--app 1", "--app 2", "--app 2"]
