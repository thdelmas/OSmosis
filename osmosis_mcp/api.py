"""HTTP client for the OSmosis app running on this machine.

The MCP server never flashes by itself. Tasks belong to the web app, so a
flash keeps running if the agent session that started it goes away.
"""

import os
from urllib.parse import urlsplit

import requests
from mcp.server.mcpserver.exceptions import ToolError

from web.security import _load_token

DEFAULT_URL = "http://127.0.0.1:5000"
_LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def base_url() -> str:
    """The app's URL. Loopback only: file paths and USB are this machine's."""
    url = os.environ.get("OSMOSIS_URL", DEFAULT_URL).rstrip("/")
    if urlsplit(url).hostname not in _LOOPBACK:
        raise ToolError(f"OSMOSIS_URL must point at this machine, got {url!r}.")
    return url


def call(method: str, path: str, *, timeout: float = 60, **kwargs):
    """Call the app and return its JSON. Failures become ToolError."""
    url = base_url()
    headers = {}
    token = _load_token()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with requests.Session() as session:
            session.trust_env = False  # never send this through a proxy
            resp = session.request(
                method,
                url + path,
                headers=headers,
                timeout=timeout,
                allow_redirects=False,
                **kwargs,
            )
    except requests.ConnectionError as e:
        raise ToolError(
            f"OSmosis is not running at {url}. "
            "Ask the user to start it with `make serve`."
        ) from e
    except requests.Timeout as e:
        raise ToolError(
            f"OSmosis did not answer {path} within {timeout:.0f}s. "
            "If this call starts an operation, check list_tasks before retrying."
        ) from e

    try:
        data = resp.json()
    except ValueError as e:
        raise ToolError(
            f"{url} answered {path} with HTTP {resp.status_code} and no JSON. "
            "Is another program using this port?"
        ) from e
    if not resp.ok:
        raise ToolError(f"HTTP {resp.status_code} from {path}: {data}")
    return data


def get(path: str, *, timeout: float = 60, **params):
    return call("GET", path, timeout=timeout, params=params)


def post(path: str, body: dict | None = None, *, timeout: float = 60):
    return call("POST", path, timeout=timeout, json=body or {})
