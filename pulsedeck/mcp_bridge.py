"""MCP Stdio Bridge connecting Antigravity to PulseDeck Mobile Confirmations & AI Actions."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any

from pulsedeck.config import ConfigManager


def _local_base_url() -> str:
    env_url = os.environ.get("PULSEDECK_URL", "").strip()
    if env_url:
        return env_url.rstrip("/")
    try:
        cfg = ConfigManager().data
        port = int(cfg.get("http_port", 8444))
    except Exception:
        port = 8444
    return f"http://127.0.0.1:{port}"


def _http_post_json(path: str, payload: dict[str, Any], timeout: int = 125) -> dict[str, Any]:
    url = f"{_local_base_url()}{path}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        return {"ok": False, "error": f"PulseDeck Studio nicht erreichbar ({url}): {exc}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


TOOLS_SPEC = [
    {
        "name": "ask_phone_confirmation",
        "description": (
            "Sendet eine interaktive Bestätigungsanfrage direkt an das gekoppelte Smartphone "
            "(mit Bestätigen/Ablehnen + optionaler Notiz) und wartet auf die Entscheidung des Nutzers."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Kurze Überschrift, z.B. 'Deployment freigeben?'"},
                "message": {"type": "string", "description": "Beschreibung der Frage oder Aktion."},
                "confirm_label": {"type": "string", "description": "Optionales Label für Ja-Button"},
                "deny_label": {"type": "string", "description": "Optionales Label für Nein-Button"},
                "timeout_seconds": {"type": "integer", "description": "Wartezeit in Sekunden (Standard 120)"},
            },
            "required": ["title", "message"],
        },
    },
    {
        "name": "notify_phone",
        "description": "Sendet eine kurze Benachrichtigung an das gekoppelte Smartphone über PulseDeck.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Kurzer Titel"},
                "message": {"type": "string", "description": "Nachrichtentext"},
            },
            "required": ["title", "message"],
        },
    },
]


def handle_rpc_request(req: dict[str, Any]) -> dict[str, Any] | None:
    """Handle a single JSON-RPC 2.0 MCP message cleanly."""
    method = req.get("method")
    req_id = req.get("id")
    params = req.get("params") or {}

    if method == "notifications/initialized" or req_id is None:
        return None

    if method == "initialize":
        proto = params.get("protocolVersion") or "2024-11-05"
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": proto,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "pulsedeck-bridge", "version": "1.0.0"},
            },
        }

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS_SPEC}}

    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        if name == "ask_phone_confirmation":
            timeout = max(5, min(600, int(args.get("timeout_seconds", 120))))
            res = _http_post_json(
                "/api/approvals?wait=1",
                {
                    "title": args.get("title", "Antigravity Bestätigung"),
                    "message": args.get("message", "Bitte bestätigen."),
                    "source": "Antigravity",
                    "confirm_label": args.get("confirm_label", "✅ Bestätigen"),
                    "deny_label": args.get("deny_label", "❌ Ablehnen"),
                    "timeout_seconds": timeout,
                },
                timeout=timeout + 5,
            )
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
                    "isError": not res.get("ok", False),
                },
            }
        if name == "notify_phone":
            res = _http_post_json(
                "/api/notify",
                {"title": args.get("title", "Antigravity"), "message": args.get("message", "")},
                timeout=10,
            )
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
                    "isError": not res.get("ok", False),
                },
            }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Unbekanntes Tool: {name}"},
        }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Methode nicht unterstützt: {method}"},
    }


def serve_stdio() -> int:
    """Run MCP Stdio JSON-RPC loop."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle_rpc_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(serve_stdio())
