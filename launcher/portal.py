"""The portal: one HTML page plus a small JSON API, on 127.0.0.1 only."""
from __future__ import annotations

import json
import logging
import re
import socket
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from .logfile import tail
from .supervisor import Supervisor, UnknownService

log = logging.getLogger(__name__)

INDEX = Path(__file__).parent / "static" / "index.html"
_ACTION = re.compile(r"^/api/services/([^/]+)/(start|stop|restart)$")
_LOG = re.compile(r"^/api/services/([^/]+)/log$")


def make_server(sup: Supervisor, port: int, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version = "launcher"

        def do_GET(self) -> None:
            if not self._host_ok():
                return
            url = urlsplit(self.path)
            if url.path == "/":
                return self._send(HTTPStatus.OK, INDEX.read_bytes(), "text/html; charset=utf-8")
            if url.path == "/api/status":
                return self._json(sup.status())
            m = _LOG.match(url.path)
            if m:
                lines = parse_qs(url.query).get("lines", ["200"])[0]
                lines = max(1, min(int(lines) if lines.isdigit() else 200, 5000))
                try:
                    path = sup.log_path(unquote(m.group(1)))
                except UnknownService:
                    return self._json({"error": "없는 서비스입니다"}, HTTPStatus.NOT_FOUND)
                return self._send(HTTPStatus.OK, tail(path, lines).encode("utf-8"), "text/plain; charset=utf-8")
            self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            if not self._host_ok():
                return
            origin = self.headers.get("Origin")
            if origin and urlsplit(origin).netloc not in allowed_hosts:
                return self._json({"error": "다른 출처의 요청은 받지 않습니다"}, HTTPStatus.FORBIDDEN)
            path = urlsplit(self.path).path
            if path == "/api/reload":
                return self._json(sup.reload())
            if path == "/api/restart-all":
                return self._json({"ok": True, "restarted": sup.restart_all()})
            m = _ACTION.match(path)
            if not m:
                return self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)
            name, action = unquote(m.group(1)), m.group(2)
            try:
                getattr(sup, action)(name)
            except UnknownService:
                return self._json({"error": "없는 서비스입니다"}, HTTPStatus.NOT_FOUND)
            status = next(s["status"] for s in sup.status()["services"] if s["name"] == name)
            self._json({"ok": True, "status": status})

        def _host_ok(self) -> bool:
            # Rejects DNS-rebinding pages that reach 127.0.0.1 under another host name.
            if self.headers.get("Host") in allowed_hosts:
                return True
            self._json({"error": "bad host"}, HTTPStatus.FORBIDDEN)
            return False

        def _json(self, data, status: HTTPStatus = HTTPStatus.OK) -> None:
            self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _send(self, status: HTTPStatus, body: bytes, ctype: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt: str, *args) -> None:
            # The default writes to stderr, which is None under pythonw.
            log.debug("portal: " + fmt, *args)

    return _ExclusiveServer((host, port), Handler)


class _ExclusiveServer(ThreadingHTTPServer):
    """No SO_REUSEADDR: on Windows it would let a second launcher share the port (spec R21)."""

    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()
