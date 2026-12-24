"""Human approval for operations that can erase or brick a device.

A flash tool never takes a "confirm" argument, because the agent would fill it
in. The question goes to the person through MCP elicitation, and a client that
cannot ask gets an error instead of a flash.
"""

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from mcp.server.mcpserver import AcceptedElicitation, ElicitationResult
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

from osmosis_mcp import api


class Approval(BaseModel):
    approve: bool = Field(
        title="Yes, do this to my device",
        description="Leave unticked to stop here.",
    )


@dataclass(frozen=True)
class Plan:
    """What is about to happen. `message` is exactly what the person reads."""

    message: str
    path: str


@lru_cache(maxsize=16)
def _hash(path: str, _inode: int, _size: int, _mtime_ns: int) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def firmware_file(path: str) -> tuple[Path, str]:
    """Resolve a local firmware path and hash it (cached until it changes)."""
    file = Path(path).expanduser()
    if not file.is_absolute():
        raise ToolError(f"Give an absolute path, got {path!r}.")
    if not file.is_file():
        raise ToolError(f"No such file: {file}")
    file = file.resolve()
    st = file.stat()
    return file, _hash(str(file), st.st_ino, st.st_size, st.st_mtime_ns)


def only_device(modes: tuple[str, ...]) -> dict:
    """The single connected device, or an error.

    The app's flash routes do not take a serial, so with two devices plugged in
    there is no telling which one would be written.
    """
    devices = api.get("/api/devices/connected")["devices"]
    if len(devices) != 1:
        raise ToolError(
            f"Exactly one device must be connected, found {len(devices)}: "
            + str([d.get("display_name") for d in devices])
        )
    device = devices[0]
    if device.get("mode") not in modes:
        raise ToolError(
            f"{device.get('display_name') or 'The device'} is in mode "
            f"{device.get('mode')!r}; this needs one of {list(modes)}."
        )
    return device


def require_idle() -> None:
    running = [
        t["id"] for t in api.get("/api/tasks") if t["status"] == "running"
    ]
    if running:
        raise ToolError(
            f"Another OSmosis task is running ({', '.join(running)}). "
            "Wait for it to finish; two tasks on one device can brick it."
        )


def require_brand(device: dict, brand: str) -> None:
    text = f"{device.get('brand', '')} {device.get('display_name', '')}"
    if brand.lower() not in text.lower():
        raise ToolError(
            f"This only works on {brand} devices, and the connected one is "
            f"{text.strip() or 'unidentified'}."
        )


def _describe(device: dict) -> str:
    parts = [device.get("display_name") or "Unidentified device"]
    for key in ("model", "codename", "serial", "mode"):
        if device.get(key):
            parts.append(f"{key} {device[key]}")
    return ", ".join(parts)


def _battery_line(device: dict) -> str:
    # Only a normally booted device reports its battery. No percentage here:
    # the text must not change while the person is reading it.
    if device["mode"] != "device":
        return "Battery: cannot be read in this mode, make sure it is charged"
    if not api.get("/api/battery-check").get("ok"):
        raise ToolError(
            "Battery is under 25% and not charging. Charge the device first."
        )
    return "Battery: OK"


def flash_plan(action: str, path: str, device: dict, consequence: str) -> Plan:
    """Describe a flash. Raises ToolError if it should not go ahead."""
    require_idle()
    file, sha256 = firmware_file(path)
    known = api.get(f"/api/registry/lookup/{sha256}")

    lines = [
        action,
        "",
        f"Device: {_describe(device)}",
        f"File: {file}",
        f"SHA256: {sha256}",
        "Registry: "
        + (
            "seen before (flashed earlier, or listed in a device profile)"
            if known
            else "NOT seen before, its origin is unverified"
        ),
        _battery_line(device),
    ]
    names = [device.get(k, "").lower() for k in ("codename", "model")]
    names = [n for n in names if n]
    if not any(n in file.name.lower() for n in names):
        lines.append(
            "WARNING: the file name does not mention this device. "
            "Firmware for another model can brick it."
        )
    lines += ["", consequence, "Do not unplug the device once this starts."]
    return Plan(message="\n".join(lines), path=str(file))


def require_approval(answer: ElicitationResult[Approval]) -> None:
    if not isinstance(answer, AcceptedElicitation) or not answer.data.approve:
        raise ToolError(
            "The user did not approve this. Nothing was done. "
            "Do not retry unless they ask."
        )


def require_unchanged(approved: Plan, now: Plan) -> None:
    """The device or file may have changed while the question was open."""
    if approved != now:
        raise ToolError(
            "The device or the file changed after the user approved. "
            "Nothing was done. Check both, then start again."
        )
