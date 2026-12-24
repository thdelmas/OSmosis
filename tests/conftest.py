"""Keep the test suite away from real hardware and from the user's files.

Many routes start a background task that calls adb, fastboot and friends. With
a phone plugged in, an unmocked test would really change it. So the whole run
gets fake device tools, and a temporary home directory.

The emulator tests need the real adb. They run alone, with `pytest --avd`.
"""

import os
import tempfile
from pathlib import Path

import pytest

# `sudo` is here so that no test can write to a disk or install a package.
DEVICE_TOOLS = (
    "adb",
    "avrdude",
    "dfu-util",
    "edl",
    "esptool",
    "esptool.py",
    "fastboot",
    "flashrom",
    "heimdall",
    "st-flash",
    "st-info",
    "sudo",
)

FAKE_TOOL = """#!/bin/sh
# Test stand-in: no device is ever connected.
if [ "$1" = devices ]; then
    [ "${0##*/}" = adb ] && echo "List of devices attached"
    exit 0
fi
echo "${0##*/}: disabled in tests" >&2
exit 1
"""


def pytest_addoption(parser):
    parser.addoption(
        "--avd",
        action="store_true",
        help="run only the emulator tests, with the real adb",
    )


def pytest_configure(config):
    # Runs before any test module is imported: web.core reads the home
    # directory at import time.
    if config.getoption("--avd"):
        return
    sandbox = tempfile.TemporaryDirectory(
        prefix="osmosis-tests-", ignore_cleanup_errors=True
    )
    config.add_cleanup(sandbox.cleanup)
    home, tools = Path(sandbox.name, "home"), Path(sandbox.name, "bin")
    home.mkdir()
    tools.mkdir()
    for name in DEVICE_TOOLS:
        (tools / name).write_text(FAKE_TOOL)
        (tools / name).chmod(0o755)
    os.environ["HOME"] = str(home)
    os.environ["PATH"] = f"{tools}{os.pathsep}{os.environ['PATH']}"


def pytest_collection_modifyitems(config, items):
    only_avd = config.getoption("--avd")
    skip = pytest.mark.skip(
        reason="needs a run without --avd"
        if only_avd
        else "emulator test, run with --avd"
    )
    for item in items:
        if bool(item.get_closest_marker("avd")) != only_avd:
            item.add_marker(skip)
