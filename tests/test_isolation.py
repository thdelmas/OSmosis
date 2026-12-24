"""The suite must not reach real devices or the real home directory."""

import pwd
import shutil
import subprocess
from os import getuid
from pathlib import Path

import pytest

from tests.conftest import DEVICE_TOOLS
from web import core


@pytest.mark.parametrize("tool", DEVICE_TOOLS)
def test_device_tools_are_fake(tool):
    # Both ways the app finds a tool: plain PATH, and tool_path().
    for path in (None, core.tool_path()):
        found = shutil.which(tool, path=path)
        assert "disabled in tests" in Path(found).read_text()


def test_no_device_is_visible():
    out = subprocess.run(["adb", "devices"], capture_output=True, text=True)
    assert out.stdout == "List of devices attached\n"


def test_home_is_temporary():
    real = Path(pwd.getpwuid(getuid()).pw_dir)
    assert Path.home() != real
    assert core.BACKUP_DIR.is_relative_to(Path.home())
