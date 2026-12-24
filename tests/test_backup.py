"""What a backup reports must match what it saved. adb is a script here."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from web.app import app
from web.core import tasks

# Partitions: boot and recovery copy fine, modem is cut short, efs is empty.
ROOTED = """#!/bin/sh
case "$*" in
    devices) echo "List of devices attached" ;;
    *"su -c id") echo "uid=0(root)" ;;
    *"su -c ls "*) echo "boot recovery misc PARTS" ;;
    *by-name/boot*|*by-name/recovery*|*by-name/misc*) printf data ;;
    *by-name/modem*) printf da; exit 1 ;;
    *by-name/efs*) ;;
    *) exit 1 ;;
esac
"""
NO_ROOT = """#!/bin/sh
case "$1" in
    devices) echo "List of devices attached" ;;
    pull) mkdir -p "$3" && echo photo > "$3/a.jpg" ;;
    *) exit 1 ;;
esac
"""
UNPLUGGED = """#!/bin/sh
[ "$1" = devices ]
"""


@pytest.fixture
def backup(tmp_path, monkeypatch):
    store = tmp_path / "backups"
    monkeypatch.setattr("web.routes.backup.BACKUP_DIR", store)
    app.config["TESTING"] = True

    def run(adb, path="/api/backup", **body):
        tools = tmp_path / "bin"
        tools.mkdir()
        (tools / "adb").write_text(adb)
        (tools / "adb").chmod(0o755)
        monkeypatch.setenv("PATH", str(tools), prepend=":")
        with app.test_client() as client:
            task_id = client.post(path, json=body).get_json()["task_id"]
        task = tasks[task_id]
        task.thread.join(timeout=20)
        files = {
            str(f.relative_to(next(store.iterdir())))
            for f in store.rglob("*")
            if f.is_file()
        }
        return task, files, " ".join(line["msg"] for line in task.log)

    run.store = store
    return run


def test_everything_saved(backup):
    task, files, log = backup(ROOTED, partitions=["boot", "recovery"])
    assert task.status == "done"
    assert files == {"boot.img", "recovery.img", "checksums.sha256"}
    assert "Backup complete" in log


def test_truncated_and_empty_copies_are_not_kept(backup):
    task, files, log = backup(
        ROOTED, partitions=["boot", "modem"], backup_efs=True
    )
    assert task.status == "error"
    assert files == {"boot.img", "checksums.sha256"}
    assert "INCOMPLETE, missing: modem, efs" in log


def test_nothing_saved_leaves_no_folder(backup):
    task, files, log = backup(UNPLUGGED)
    assert task.status == "error"
    assert "nothing was saved" in log
    assert list(backup.store.iterdir()) == []


def test_without_root_says_what_is_missing(backup):
    task, files, log = backup(NO_ROOT)
    assert task.status == "done"
    assert files == {"sdcard/a.jpg"}
    assert "cannot restore" in log


@pytest.mark.parametrize(
    ("parts", "status"), [("", "done"), ("modem", "error")]
)
def test_full_backup(backup, parts, status):
    task, files, _ = backup(
        ROOTED.replace("PARTS", parts), path="/api/backup/full"
    )
    assert task.status == status
    assert files == {
        "boot.img",
        "recovery.img",
        "misc.img",
        "checksums.sha256",
        "partitions.txt",
    }


def test_full_backup_without_root_leaves_no_folder(backup):
    task, files, _ = backup(NO_ROOT, path="/api/backup/full")
    assert task.status == "error"
    assert list(backup.store.iterdir()) == []


@pytest.mark.parametrize("damaged", [False, True])
def test_restore_checks_the_images_first(backup, monkeypatch, damaged):
    flashed = []
    monkeypatch.setattr(
        "web.routes.flash._heimdall_flash",
        lambda _task, args: flashed.append(args) or 0,
    )
    backup(ROOTED, partitions=["boot"])
    folder = next(backup.store.iterdir())
    if damaged:
        (folder / "boot.img").write_bytes(b"other")

    with app.test_client() as client:
        resp = client.post(
            "/api/backup/restore", json={"backup_name": folder.name}
        )
    task = tasks[resp.get_json()["task_id"]]
    task.thread.join(timeout=20)

    if damaged:
        assert task.status == "error"
        assert flashed == []
    else:
        assert task.status == "done"
        assert flashed == [["flash", "--BOOT", str(folder / "boot.img")]]
