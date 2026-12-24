"""Tests for the MCP server. A fake app records what would be flashed."""

import asyncio
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

pytest.importorskip("mcp")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp import Client
from mcp.types import ElicitResult

from osmosis_mcp import api
from osmosis_mcp.server import mcp

PIXEL = {
    "display_name": "Pixel 4a (5G)",
    "model": "Pixel 4a (5G)",
    "codename": "bramble",
    "serial": "TEST123",
    "mode": "device",
}
SAMSUNG = {
    "display_name": "Samsung Galaxy Tab S",
    "brand": "Samsung",
    "model": "SM-T805",
    "codename": "chagalllte",
    "serial": "TEST456",
    "mode": "device",
}
FASTBOOT = {**PIXEL, "mode": "fastboot", "unlocked": True}
FLASH_PATHS = {
    "/api/sideload",
    "/api/flash/recovery",
    "/api/flash/stock",
    "/api/fastboot/flash",
}


class FakeApp:
    def __init__(self):
        self.devices = [PIXEL]
        self.tasks = []
        self.battery_ok = True
        self.posts = []
        self.headers = []

    def answer(self, path):
        if path == "/api/devices/connected":
            return {"devices": self.devices, "count": len(self.devices)}
        if path == "/api/tasks":
            return self.tasks
        if path == "/api/battery-check":
            return {"ok": self.battery_ok}
        if path.startswith("/api/registry/lookup/"):
            return []
        return {}

    @property
    def flashes(self):
        return [p for p in self.posts if p[0] in FLASH_PATHS]


@pytest.fixture
def fake(monkeypatch):
    state = FakeApp()

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, data):
            body = json.dumps(data).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            state.headers.append(dict(self.headers))
            self._reply(state.answer(self.path.split("?")[0]))

        def do_POST(self):
            size = int(self.headers.get("Content-Length", 0))
            state.posts.append((self.path, json.loads(self.rfile.read(size))))
            self._reply({"task_id": "abc12345"})

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("OSMOSIS_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("OSMOSIS_AUTH_TOKEN", "test-token")
    yield state
    server.shutdown()
    server.server_close()


@pytest.fixture
def rom(tmp_path):
    path = tmp_path / "lineage-22.1-bramble.zip"
    path.write_bytes(b"PK\x03\x04 not a real rom")
    return path


# "auto" negotiates the newest protocol, "legacy" the older handshake that
# asks over a back channel. Clients of both kinds exist.
@pytest.fixture(params=["auto", "legacy"])
def mode(request):
    return request.param


def use(tool, args, *, mode="auto", reply=None, before_reply=None):
    """Call a tool as a client would. Returns (result, questions asked)."""
    asked = []

    async def on_question(_ctx, params):
        asked.append(params.message)
        if before_reply:
            before_reply()
        return reply

    async def go():
        callback = on_question if reply else None
        async with Client(mcp, mode=mode, elicitation_callback=callback) as c:
            return await c.call_tool(tool, args)

    return asyncio.run(go()), asked


def text(result):
    return " ".join(getattr(c, "text", "") for c in result.content)


YES = ElicitResult(action="accept", content={"approve": True})
UNTICKED = ElicitResult(action="accept", content={"approve": False})
DECLINE = ElicitResult(action="decline")
CANCEL = ElicitResult(action="cancel")


# ── The approval gate ───────────────────────────────────────────────


def test_approved_flash_is_sent(fake, rom, mode):
    result, asked = use(
        "sideload_rom", {"rom_path": str(rom)}, mode=mode, reply=YES
    )
    assert not result.is_error, text(result)
    assert fake.flashes == [
        ("/api/sideload", {"zip_path": str(rom), "recovery_type": "twrp"})
    ]
    assert len(asked) == 1
    for expected in ("bramble", "TEST123", str(rom), "SHA256", "erase"):
        assert expected in asked[0]
    assert "WARNING" not in asked[0]


@pytest.mark.parametrize("reply", [UNTICKED, DECLINE, CANCEL])
def test_refused_flash_is_not_sent(fake, rom, mode, reply):
    result, asked = use(
        "sideload_rom", {"rom_path": str(rom)}, mode=mode, reply=reply
    )
    assert len(asked) == 1
    assert result.is_error
    assert "did not approve" in text(result)
    assert fake.posts == []


def test_client_that_cannot_ask_cannot_flash(fake, rom, mode):
    try:
        result, _ = use("sideload_rom", {"rom_path": str(rom)}, mode=mode)
    except Exception:  # noqa: S110 - a protocol error is a refusal too
        pass
    else:
        assert result.is_error
    assert fake.posts == []


def test_agent_cannot_supply_the_approval(fake, rom, mode):
    args = {
        "rom_path": str(rom),
        "answer": {"action": "accept", "data": {"approve": True}},
        "plan": {"message": "x", "path": str(rom)},
    }
    use("sideload_rom", args, mode=mode, reply=DECLINE)
    assert fake.posts == []


def test_schema_hides_the_approval():
    async def go():
        async with Client(mcp) as c:
            return (await c.list_tools()).tools

    tools = {t.name: t for t in asyncio.run(go())}
    dangerous = [t for t in tools.values() if t.annotations.destructive_hint]
    assert {t.name for t in dangerous} == {
        "cancel_task",
        "sideload_rom",
        "flash_samsung_recovery",
        "flash_samsung_stock",
        "flash_fastboot_image",
    }
    for t in dangerous:
        assert not {"answer", "plan"} & set(t.input_schema["properties"])


def test_device_swapped_while_asking(fake, rom, mode):
    def swap():
        fake.devices = [{**PIXEL, "serial": "OTHER"}]

    use(
        "sideload_rom",
        {"rom_path": str(rom)},
        mode=mode,
        reply=DECLINE if mode == "auto" else YES,
        before_reply=swap,
    )
    assert fake.posts == []


def test_file_changed_while_asking(fake, rom):
    result, _ = use(
        "sideload_rom",
        {"rom_path": str(rom)},
        mode="legacy",
        reply=YES,
        before_reply=lambda: rom.write_bytes(b"PK\x03\x04 something else!"),
    )
    assert result.is_error
    assert "changed" in text(result)
    assert fake.posts == []


def test_cancel_task_asks(fake, mode):
    use("cancel_task", {"task_id": "abc"}, mode=mode, reply=DECLINE)
    assert fake.posts == []
    use("cancel_task", {"task_id": "abc"}, mode=mode, reply=YES)
    assert fake.posts == [("/api/task/abc/cancel", {})]


# ── Refusals that never reach the user ──────────────────────────────


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"devices": []}, "found 0"),
        ({"devices": [PIXEL, SAMSUNG]}, "found 2"),
        ({"devices": [{**PIXEL, "mode": "unauthorized"}]}, "unauthorized"),
        ({"devices": [{**PIXEL, "mode": "sideload"}]}, "MIAssistant"),
        ({"tasks": [{"id": "t1", "status": "running"}]}, "running"),
        ({"battery_ok": False}, "Battery"),
    ],
)
def test_unsafe_state_is_refused(fake, rom, change, reason):
    for key, value in change.items():
        setattr(fake, key, value)
    result, asked = use("sideload_rom", {"rom_path": str(rom)}, reply=YES)
    assert result.is_error
    assert reason in text(result)
    assert asked == []
    assert fake.posts == []


def test_missing_and_relative_files(fake):
    for path in ("/nonexistent/rom.zip", "rom.zip"):
        result, asked = use("sideload_rom", {"rom_path": path}, reply=YES)
        assert result.is_error
        assert asked == []


def test_other_devices_file_gets_a_warning(fake, tmp_path):
    other = tmp_path / "lineage-22.1-panther.zip"
    other.write_bytes(b"PK\x03\x04")
    _, asked = use("sideload_rom", {"rom_path": str(other)}, reply=DECLINE)
    assert "WARNING" in asked[0]


def test_samsung_tools(fake, tmp_path):
    image = tmp_path / "twrp-chagalllte.img"
    image.write_bytes(b"img")
    stock = {"firmware_path": str(image), "model": "SM-T805"}

    result, _ = use(
        "flash_samsung_recovery", {"recovery_path": str(image)}, reply=YES
    )
    assert "Samsung" in text(result)
    assert fake.posts == []

    fake.devices = [SAMSUNG]
    result, _ = use(
        "flash_samsung_stock", {**stock, "model": "SM-T800"}, reply=YES
    )
    assert "Refusing" in text(result)
    assert fake.posts == []

    use("flash_samsung_recovery", {"recovery_path": str(image)}, reply=YES)
    use("flash_samsung_stock", stock, reply=YES)
    assert [p[0] for p in fake.flashes] == [
        "/api/flash/recovery",
        "/api/flash/stock",
    ]


def test_fastboot(fake, rom):
    args = {"image_zip": str(rom), "flash_type": "custom", "wipe": False}
    fake.devices = [{**FASTBOOT, "unlocked": False}]
    result, asked = use("flash_fastboot_image", args, reply=YES)
    assert "locked" in text(result)
    assert asked == []

    fake.devices = [FASTBOOT]
    _, asked = use("flash_fastboot_image", args, reply=YES)
    assert "may still be erased" in asked[0]
    assert fake.flashes == [("/api/fastboot/flash", args)]


# ── Inputs and connection ───────────────────────────────────────────


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        (
            "download_rom",
            {
                "url": "https://x.org/a",
                "filename": "a.zip",
                "codename": "a/b",
            },
        ),
        (
            "download_rom",
            {"url": "http://x.org/a", "filename": "a.zip", "codename": "a"},
        ),
        ("backup_partitions", {"partitions": ["boot; reboot"]}),
        ("backup_partitions", {"partitions": ["$(id)"]}),
    ],
)
def test_bad_input_is_refused(fake, tool, args):
    result, _ = use(tool, args)
    assert result.is_error
    assert fake.posts == []


def test_token_is_sent(fake):
    use("list_tasks", {})
    assert fake.headers[0]["Authorization"] == "Bearer test-token"


def test_app_not_running(monkeypatch):
    monkeypatch.setenv("OSMOSIS_URL", "http://127.0.0.1:1")
    result, _ = use("system_status", {})
    assert "make serve" in text(result)


def test_only_loopback(monkeypatch):
    for url in ("http://192.168.1.5:5000", "http://127.0.0.1.evil.org"):
        monkeypatch.setenv("OSMOSIS_URL", url)
        with pytest.raises(api.ToolError):
            api.base_url()
