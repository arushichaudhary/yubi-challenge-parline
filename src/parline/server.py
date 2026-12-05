"""Dependency-free HTTP server: JSON API plus the single-page UI."""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import api

WEB = Path(__file__).parent / "web"
MAX_BODY = 1_000_000
ROUTES = {
    "/api/analyze": api.analyze,
    "/api/book": api.order_book,
    "/api/curve": api.curve_spread,
    "/api/verify": api.verify,
}
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/logo.svg": ("logo.svg", "image/svg+xml"),
}


class Handler(BaseHTTPRequestHandler):
    server_version = "Parline"

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj) -> None:
        self._send(code, json.dumps(obj).encode(), "application/json")

    def do_GET(self) -> None:
        path = self.path.split("?")[0]
        if path in STATIC:
            name, ctype = STATIC[path]
            self._send(200, (WEB / name).read_bytes(), ctype)
        elif path == "/api/sample":
            self._json(200, api.sample())
        elif path == "/api/health":
            self._json(200, api.health())
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        fn = ROUTES.get(self.path.split("?")[0])
        if fn is None:
            return self._json(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > MAX_BODY:
                return self._json(413, {"error": "request too large"})
            payload = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(payload, dict):
                raise api.InputError("request body must be a JSON object")
            self._json(200, fn(payload))
        except json.JSONDecodeError:
            self._json(400, {"error": "request body is not valid JSON"})
        except api.InputError as exc:
            self._json(400, {"error": str(exc)})

    def log_message(self, fmt, *args) -> None:  # keep the console quiet
        pass


def make_server(host: str = "127.0.0.1", port: int = 8000) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), Handler)


def main() -> None:
    ap = argparse.ArgumentParser(description="Run the Parline web UI")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    srv = make_server(args.host, args.port)
    print(f"Parline is running at http://{args.host}:{args.port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
