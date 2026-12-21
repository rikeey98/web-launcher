"""Minimal service template: serves a page on the port the launcher passes in PORT.

Copy this folder, replace the handler with your own, and add an entry to services.toml.
Standard library only.
"""
import html
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "9001"))
NAME = os.path.basename(os.getcwd())
STARTED = time.strftime("%Y-%m-%d %H:%M:%S")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            body, ctype = json.dumps({"ok": True}).encode(), "application/json"
        else:
            body = (f"<!DOCTYPE html><meta charset='utf-8'><title>{html.escape(NAME)}</title>"
                    f"<h1>{html.escape(NAME)}</h1><p>포트 {PORT}에서 실행 중 · 시작 {STARTED}</p>").encode()
            ctype = "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        # stdout goes to the launcher's per-service log file.
        print(f"{self.address_string()} {fmt % args}", flush=True)


if __name__ == "__main__":
    print(f"{NAME} listening on http://127.0.0.1:{PORT}/", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
