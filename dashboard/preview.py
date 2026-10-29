#!/usr/bin/env python3
"""Serve the dashboard preview on loopback, without importing any trading code."""
import json
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


class PreviewHandler(SimpleHTTPRequestHandler):
    def reject_api(self):
        payload = json.dumps({"detail": "Preview only: no broker connection or trading API."}).encode()
        self.send_response(403)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path.startswith("/api/"):
            self.reject_api()
        elif path == "/" or path.startswith("/static/"):
            super().do_GET()
        else:
            self.send_error(404)

    def do_HEAD(self):
        if urlsplit(self.path).path == "/" or urlsplit(self.path).path.startswith("/static/"):
            super().do_HEAD()
        else:
            self.send_error(404)

    do_POST = reject_api
    do_PUT = reject_api
    do_DELETE = reject_api


if __name__ == "__main__":
    port = int(os.getenv("DASHBOARD_PREVIEW_PORT", "8800"))
    handler = partial(PreviewHandler, directory=str(Path(__file__).resolve().parent))
    print(f"Dashboard preview: http://127.0.0.1:{port}/?preview=1", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), handler).serve_forever()
