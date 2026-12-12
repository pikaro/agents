"""Minimal client for the MCP gateway's streamable-HTTP endpoint.

The sandbox proxy replaces the bearer sentinel with real credentials, and the
gateway holds the OAuth session of every MCP server it fronts, so callers need
no token of their own.
"""

import itertools
import json
import os
import threading
import urllib.request
from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Self

_PROTOCOL_VERSION = "2025-06-18"
_SENTINEL = "proxy-managed"


class GatewayError(RuntimeError):
    """A JSON-RPC error, a tool error or an unexpected response."""


class Gateway:
    """One MCP session with the gateway, safe to use from several threads."""

    def __init__(self, url: str | None = None, workers: int = 16) -> None:
        resolved = url or os.environ.get("MCP_GATEWAY_URL")
        if not resolved:
            raise GatewayError("MCP_GATEWAY_URL is not set and no URL was given")
        self._url = resolved
        self._workers = workers
        self._session: str | None = None
        self._ids = itertools.count(1)
        self._ids_lock = threading.Lock()

    def __enter__(self) -> Self:
        _, headers = self._post({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {
            "protocolVersion": _PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "openproject-planning", "version": "1"},
        }})
        self._session = headers.get("Mcp-Session-Id")
        if not self._session:
            raise GatewayError("the gateway returned no session id")
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return self

    def __exit__(self, *_: object) -> None:
        if self._session:
            request = urllib.request.Request(self._url, method="DELETE", headers=self._headers())
            with urllib.request.urlopen(request, timeout=30):
                pass
            self._session = None

    def call(self, tool: str, arguments: dict[str, Any] | None = None) -> Any:
        """Call a tool and return its result text parsed as JSON. A refusal raises GatewayError."""
        with self._ids_lock:
            request_id = next(self._ids)
        body, _ = self._post({"jsonrpc": "2.0", "id": request_id, "method": "tools/call",
                              "params": {"name": tool, "arguments": arguments or {}}})
        result = body.get("result")
        if result is None:
            raise GatewayError(f"{tool}: {body.get('error', body)}")
        text = "\n".join(_content_text(part) for part in result.get("content", []))
        if result.get("isError"):
            raise GatewayError(f"{tool}: {text}")
        parsed = json.loads(text)
        # the OpenProject server reports refused requests, such as a failed validation, as a normal result
        if isinstance(parsed, dict) and parsed.keys() == {"error"}:
            raise GatewayError(f"{tool}: {parsed['error']}")
        return parsed

    def map(self, tool: str, argument_sets: Iterable[dict[str, Any]]) -> list[Any]:
        """Call one tool once per argument set, in parallel, keeping the order."""
        with ThreadPoolExecutor(self._workers) as pool:
            return list(pool.map(lambda args: self.call(tool, args), argument_sets))

    def _headers(self) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {_SENTINEL}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self._session:
            headers["Mcp-Session-Id"] = self._session
        return headers

    def _post(self, message: dict[str, Any]) -> tuple[dict[str, Any], Any]:
        request = urllib.request.Request(
            self._url, data=json.dumps(message).encode(), method="POST", headers=self._headers())
        with urllib.request.urlopen(request, timeout=120) as response:
            raw = response.read().decode()
            headers = response.headers
            content_type = headers.get("Content-Type", "")
        if "id" not in message:
            return {}, headers
        if content_type.startswith("text/event-stream"):
            for event in _sse_data(raw):
                if event.get("id") == message["id"]:
                    return event, headers
            raise GatewayError(f"{message['method']}: no response event in the stream")
        return json.loads(raw), headers


def _content_text(part: dict[str, Any]) -> str:
    match part:
        case {"type": "text", "text": str(text)}:
            return text
        case {"type": "resource", "resource": {"text": str(text)}}:
            return text
        case _:
            raise GatewayError(f"unsupported content part type {part.get('type')!r}")


def _sse_data(raw: str) -> Iterator[dict[str, Any]]:
    data: list[str] = []
    for line in [*raw.splitlines(), ""]:
        if line.startswith("data:"):
            data.append(line[5:].strip())
        elif not line and data:
            yield json.loads("\n".join(data))
            data = []
