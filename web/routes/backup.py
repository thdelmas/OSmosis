"""Backup, restore, and backup listing routes."""

import subprocess
from pathlib import Path

from flask import Blueprint, jsonify, request

from web.core import BACKUP_DIR, Task, start_task
from web.registry import sha256_file

bp = Blueprint("backup", __name__)


def _dump_partition(part: str, dest: Path, timeout: int) -> str:
    """Copy one partition to `dest`. Returns "" or the reason it failed.

    A failed copy leaves no file: restoring a truncated image can brick the
    device.
    """
    cmd = (
        f"dd if=$(ls /dev/block/platform/*/by-name/{part} "
        f"/dev/block/by-name/{part} 2>/dev/null | head -1)"
    )
    try:
        with open(dest, "wb") as f:
            rc = subprocess.run(
                ["adb", "shell", "su", "-c", cmd],
                stdout=f,
                stderr=subprocess.DEVNULL,
                timeout=timeout,
            ).returncode
        if rc != 0:
            error = f"copy failed (exit {rc})"
        elif dest.stat().st_size == 0:
            error = "nothing was read"
        else:
            return ""
    except subprocess.TimeoutExpired:
        error = f"timed out after {timeout}s"
    except OSError as e:
        error = str(e)
    dest.unlink(missing_ok=True)
    return error


def _has_root() -> bool:
    try:
        result = subprocess.run(
            ["adb", "shell", "su", "-c", "id"],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except subprocess.TimeoutExpired:
        return False  # the root prompt on the device was not answered
    return "uid=0" in result.stdout


def _write_checksums(backup_path: Path) -> None:
    images = sorted(backup_path.glob("*.img"))
    if images:
        (backup_path / "checksums.sha256").write_text(
            "".join(f"{sha256_file(f)}  {f.name}\n" for f in images)
        )


def _finish(task: Task, backup_path: Path, failed: list[str]) -> None:
    """End a backup task with a status that matches what was saved."""
    try:
        backup_path.rmdir()  # only succeeds if nothing was saved
        empty = True
    except OSError:
        empty = False
    if task.cancelled:
        return  # cancel() already ended the task
    if empty:
        task.emit("Backup failed: nothing was saved.", "error")
    elif failed:
        task.emit(
            f"Backup INCOMPLETE, missing: {', '.join(failed)}. "
            f"The rest is in {backup_path}",
            "error",
        )
    else:
        task.emit(f"Backup complete: {backup_path}", "success")
    task.done(not empty and not failed)


@bp.route("/api/backup", methods=["POST"])
def api_backup():
    """Backup device partitions via ADB."""
    partitions = request.json.get("partitions", ["boot", "recovery"])
    backup_efs = request.json.get("backup_efs", False)
    device_label = request.json.get("label", "").strip()

    def _run(task: Task):
        import re
        from datetime import datetime

        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        safe_label = (
            re.sub(r"[^a-zA-Z0-9_-]", "-", device_label)[:40]
            if device_label
            else ""
        )
        folder_name = f"{safe_label}-{timestamp}" if safe_label else timestamp
        backup_path = BACKUP_DIR / folder_name
        backup_path.mkdir(parents=True, exist_ok=True)
        task.emit(f"Backup directory: {backup_path}")

        failed = []
        if task.run_shell(["adb", "devices"]) != 0:
            task.emit("ADB not available.", "error")
            _finish(task, backup_path, failed)
            return

        if _has_root():
            task.emit("Root access available.", "success")
            for part in partitions:
                if task.cancelled:
                    break
                task.emit(f"Backing up {part}...")
                dest = backup_path / f"{part}.img"
                error = _dump_partition(part, dest, timeout=120)
                if error:
                    task.emit(f"Failed to back up {part}: {error}.", "error")
                    failed.append(part)
                else:
                    task.emit(
                        f"{part} saved ({dest.stat().st_size // 1024}K).",
                        "success",
                    )

            if backup_efs and not task.cancelled:
                task.emit("Backing up EFS...")
                dest = backup_path / "efs.img"
                error = _dump_partition("efs", dest, timeout=120)
                if error:
                    task.emit(
                        f"EFS image: {error}. Trying adb pull /efs ...", "warn"
                    )
                    folder = str(backup_path / "efs-folder")
                    if task.run_shell(["adb", "pull", "/efs", folder]) != 0:
                        failed.append("efs")
                else:
                    task.emit(
                        f"EFS saved ({dest.stat().st_size // 1024}K).",
                        "success",
                    )
            _write_checksums(backup_path)
        else:
            task.emit("No root access. Pulling /sdcard/ instead.", "warn")
            folder = str(backup_path / "sdcard")
            if task.run_shell(["adb", "pull", "/sdcard/", folder]) != 0:
                failed.append("sdcard")
            else:
                task.emit(
                    "Only /sdcard was copied. Without the partitions, this "
                    "backup cannot restore the system.",
                    "warn",
                )

        _finish(task, backup_path, failed)

    task_id = start_task(_run)
    return jsonify({"task_id": task_id})


@bp.route("/api/backup/full", methods=["POST"])
def api_backup_full():
    """Full NAND backup for Samsung devices — all partitions including system.

    Requires root access (TWRP or rooted device).
    """

    def _run(task: Task):
        from datetime import datetime

        backup_path = BACKUP_DIR / datetime.now().strftime("%Y%m%d-%H%M%S-full")
        backup_path.mkdir(parents=True, exist_ok=True)
        task.emit(f"Full backup directory: {backup_path}")

        if task.run_shell(["adb", "devices"]) != 0:
            task.emit("ADB not available.", "error")
            _finish(task, backup_path, [])
            return

        if not _has_root():
            task.emit("Root access required for full NAND backup.", "error")
            task.emit("Boot into TWRP recovery for root ADB access.", "warn")
            _finish(task, backup_path, [])
            return

        task.emit("Root access confirmed.", "success")

        # Discover all partitions from the partition table
        task.emit("Discovering partitions...")
        result = subprocess.run(
            [
                "adb",
                "shell",
                "su",
                "-c",
                "ls /dev/block/platform/*/by-name/ 2>/dev/null || ls /dev/block/by-name/ 2>/dev/null",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        partitions = [
            p.strip() for p in result.stdout.strip().split() if p.strip()
        ]

        if not partitions:
            task.emit("Could not discover partitions.", "error")
            _finish(task, backup_path, [])
            return

        task.emit(
            f"Found {len(partitions)} partitions: {', '.join(partitions[:10])}{'...' if len(partitions) > 10 else ''}"
        )

        # Core partitions to always back up
        core_parts = ["boot", "recovery", "efs", "param", "modem"]
        # Large partitions
        large_parts = ["system", "super", "cache", "hidden", "userdata"]
        target_parts = [p for p in partitions if p in core_parts + large_parts]
        other_parts = [
            p for p in partitions if p not in core_parts + large_parts
        ]

        task.emit(f"Backing up {len(target_parts)} core/large partitions...")

        failed = []
        for part in target_parts:
            if task.cancelled:
                break
            task.emit(f"Backing up {part}...")
            dest = backup_path / f"{part}.img"
            error = _dump_partition(part, dest, timeout=600)
            if error:
                task.emit(f"  {part}: {error}", "error")
                failed.append(part)
            else:
                size_mb = dest.stat().st_size / (1024 * 1024)
                task.emit(f"  {part}: {size_mb:.1f} MB", "success")

        # Small unknown partitions are a bonus: skipping one is not a failure
        for part in other_parts:
            if task.cancelled:
                break
            dest = backup_path / f"{part}.img"
            error = _dump_partition(part, dest, timeout=60)
            if not error and dest.stat().st_size >= 100 * 1024 * 1024:
                dest.unlink()
                error = "larger than 100 MB"
            if error:
                task.emit(f"  {part}: skipped, {error}", "warn")
            else:
                size_mb = dest.stat().st_size / (1024 * 1024)
                task.emit(f"  {part}: {size_mb:.1f} MB", "success")

        _write_checksums(backup_path)
        if any(backup_path.iterdir()):
            (backup_path / "partitions.txt").write_text(
                "\n".join(partitions) + "\n"
            )
        _finish(task, backup_path, failed)

    task_id = start_task(_run)
    return jsonify({"task_id": task_id})


@bp.route("/api/backup/list")
def api_backup_list():
    """List all available backups."""
    if not BACKUP_DIR.exists():
        return jsonify([])

    backups = []
    for d in sorted(BACKUP_DIR.iterdir(), reverse=True):
        if not d.is_dir():
            continue
        images = list(d.glob("*.img"))
        total_size = sum(f.stat().st_size for f in images)
        backups.append(
            {
                "name": d.name,
                "path": str(d),
                "partition_count": len(images),
                "partitions": [f.stem for f in sorted(images)],
                "total_size_mb": round(total_size / (1024 * 1024), 1),
                "has_checksums": (d / "checksums.sha256").exists(),
                "is_full": d.name.endswith("-full"),
            }
        )
    return jsonify(backups)


@bp.route("/api/backup/restore", methods=["POST"])
def api_restore():
    """Restore partitions from a backup via Heimdall.

    JSON body: {
        "backup_name": "20240101-120000",
        "partitions": ["boot", "recovery"]   // optional, defaults to all
    }
    """
    body = request.json or {}
    backup_name = body.get("backup_name", "")
    selected_partitions = body.get("partitions")

    backup_path = BACKUP_DIR / backup_name
    if not backup_path.is_dir():
        return jsonify({"error": f"Backup '{backup_name}' not found"}), 404

    def _run(task: Task):
        from web.routes.flash import _heimdall_flash

        task.emit(f"Restoring from backup: {backup_name}")

        # Verify checksums first
        checksum_file = backup_path / "checksums.sha256"
        if checksum_file.exists():
            task.emit("Verifying checksums...")
            for line in checksum_file.read_text().strip().splitlines():
                parts = line.split("  ", 1)
                if len(parts) != 2:
                    continue
                expected_hash, filename = parts
                filepath = backup_path / filename
                if not filepath.exists():
                    task.emit(f"  {filename}: MISSING", "error")
                    task.done(False)
                    return
                actual_hash = hashlib.sha256(filepath.read_bytes()).hexdigest()
                if actual_hash != expected_hash:
                    task.emit(f"  {filename}: CHECKSUM MISMATCH", "error")
                    task.done(False)
                    return
                task.emit(f"  {filename}: OK", "success")

        images = list(backup_path.glob("*.img"))
        if selected_partitions:
            images = [f for f in images if f.stem in selected_partitions]

        if not images:
            task.emit("No partition images to restore.", "error")
            task.done(False)
            return

        task.emit(
            f"Restoring {len(images)} partition(s): {', '.join(f.stem for f in images)}"
        )
        task.emit("Ensure device is in Download Mode.", "warn")

        flash_args = ["flash"]
        for img in images:
            flash_args.extend([f"--{img.stem.upper()}", str(img)])

        rc = _heimdall_flash(task, flash_args)
        if rc == 0:
            task.emit("Restore complete!", "success")
        task.done(rc == 0)

    task_id = start_task(_run)
    return jsonify({"task_id": task_id})
