"""Port checks done before a service is started."""
from __future__ import annotations

import socket
from typing import Iterable

from .config import ServiceSpec

FREE_RANGE = (9001, 9999)


def is_port_free(port: int) -> bool:
    """True if nothing listens on the port, on loopback or any interface."""
    for host in ("127.0.0.1", "0.0.0.0"):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                s.bind((host, port))
            except OSError:
                return False
    return True


def find_duplicates(specs: Iterable[ServiceSpec]) -> dict[str, str]:
    """Map each service sharing a port with another to one of the others."""
    by_port: dict[int, list[str]] = {}
    for s in specs:
        by_port.setdefault(s.port, []).append(s.name)
    result: dict[str, str] = {}
    for names in by_port.values():
        if len(names) > 1:
            for n in names:
                result[n] = ", ".join(x for x in names if x != n)
    return result


def next_free_port(used: Iterable[int], lo: int = FREE_RANGE[0], hi: int = FREE_RANGE[1]) -> int | None:
    taken = set(used)
    for port in range(lo, hi + 1):
        if port not in taken and is_port_free(port):
            return port
    return None
