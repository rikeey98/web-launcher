"""Size-capped, timestamped, UTF-8 log files."""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

MAX_BYTES = 5 * 1024 * 1024


class RotatingWriter:
    """Appends lines; when the file passes max_bytes it becomes <name>.1 (one backup kept)."""

    def __init__(self, path: Path, max_bytes: int = MAX_BYTES) -> None:
        self.path = Path(path)
        self.max_bytes = max_bytes
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = None
        self._size = 0

    def write_line(self, text: str) -> None:
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        data = f"{stamp} {text.rstrip()}\n".encode("utf-8", "replace")
        with self._lock:
            if self._fh is None:
                self._fh = open(self.path, "ab")
                self._size = self._fh.tell()
            if self._size and self._size + len(data) > self.max_bytes:
                self._rotate()
            self._fh.write(data)
            self._fh.flush()
            self._size += len(data)

    def _rotate(self) -> None:
        self._fh.close()
        os.replace(self.path, backup_path(self.path))
        self._fh = open(self.path, "ab")
        self._size = 0

    def close(self) -> None:
        with self._lock:
            if self._fh:
                self._fh.close()
                self._fh = None


def backup_path(path: Path) -> Path:
    return path.with_name(path.name + ".1")


def tail(path: Path, lines: int = 200) -> str:
    """Last `lines` lines of path, reaching into the backup if the current file is short."""
    got = _tail_file(Path(path), lines)
    if len(got) < lines:
        got = _tail_file(backup_path(Path(path)), lines - len(got)) + got
    return "\n".join(got)


def _tail_file(path: Path, lines: int) -> list[str]:
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            end = f.tell()
            block, data = 64 * 1024, b""
            while end > 0 and data.count(b"\n") <= lines:
                start = max(0, end - block)
                f.seek(start)
                data = f.read(end - start) + data
                end = start
    except FileNotFoundError:
        return []
    out = data.decode("utf-8", "replace").splitlines()
    return out[-lines:] if lines > 0 else []


def decode_output(raw: bytes) -> str:
    """Child output may be UTF-8 or the ANSI code page (cp949 on Korean Windows)."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("mbcs", "replace")
