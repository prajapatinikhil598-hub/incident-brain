"""Lightweight stdio-to-Streamable-HTTP MCP proxy for Band AI agents -> Hindsight."""

from __future__ import annotations

import json
import sys
import httpx

DEFAULT_URL = "http://127.0.0.1:8888/mcp/org:acme-fintech:platform:core/"


def _extract_jsonrpc_payload(text: str) -> str | None:
    stripped = text.strip()
    if not stripped:
        return None
    if stripped.startswith("{"):
        return stripped
    for line in stripped.splitlines():
        if line.startswith("data:"):
            payload = line[5:].strip()
            if payload:
                return payload
    return None


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URL
    base_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    session_id: str | None = None

    with httpx.Client(timeout=30.0) as client:
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue

            headers = dict(base_headers)
            if session_id:
                headers["mcp-session-id"] = session_id

            try:
                resp = client.post(url, headers=headers, json=msg)
                if "mcp-session-id" in resp.headers:
                    session_id = resp.headers["mcp-session-id"]
                payload = _extract_jsonrpc_payload(resp.text)
                if payload and "id" in msg:
                    sys.stdout.write(payload + "\n")
                    sys.stdout.flush()
            except Exception as exc:
                if "id" in msg:
                    err = {
                        "jsonrpc": "2.0",
                        "id": msg["id"],
                        "error": {"code": -32000, "message": str(exc)},
                    }
                    sys.stdout.write(json.dumps(err) + "\n")
                    sys.stdout.flush()


if __name__ == "__main__":
    main()
