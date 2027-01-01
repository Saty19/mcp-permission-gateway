"""HTTP front door: POST /mcp (JSON-RPC, JSON responses) and GET /healthz."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from ..gateway.core import Gateway, Unauthorized
from ..gateway.jsonrpc import INVALID_REQUEST, PARSE_ERROR, UNAUTHORIZED, error_response
from ..identity.keys import parse_bearer


def make_server(gateway: Gateway, host: str = "127.0.0.1", port: int = 0, max_body_bytes: int = 1_048_576) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        server_version = "mcp-permission-gateway"
        sys_version = ""

        def log_message(self, format: str, *args: Any) -> None:  # keep stdout clean
            return

        def _send(self, status: int, payload: Any) -> None:
            body = b"" if payload is None else json.dumps(payload).encode("utf-8")
            self.send_response(status)
            if payload is not None:
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/healthz":
                self._send(200, {"status": "ok"})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self) -> None:
            if self.path != "/mcp":
                self._send(404, {"error": "not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "-1"))
            except ValueError:
                length = -1
            if length < 0 or length > max_body_bytes:
                self._send(413, error_response(None, INVALID_REQUEST, "Body too large or Content-Length missing"))
                return
            raw = self.rfile.read(length)
            try:
                request = json.loads(raw)
            except (ValueError, UnicodeDecodeError):
                self._send(400, error_response(None, PARSE_ERROR, "Parse error"))
                return
            try:
                response = gateway.handle(parse_bearer(self.headers.get("Authorization")), request)
            except Unauthorized:
                rid = request.get("id") if isinstance(request, dict) else None
                self._send(401, error_response(rid, UNAUTHORIZED, "Unauthorized"))
                return
            if response is None:
                self._send(202, None)
            else:
                self._send(200, response)

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server


def serve_in_background(server: ThreadingHTTPServer) -> threading.Thread:
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return thread
