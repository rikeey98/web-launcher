"""Owns every Service: applies services.toml, reloads diffs, answers the portal."""
from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Callable

from . import config, ports
from .config import ConfigError, ServiceSpec
from .service import Service

log = logging.getLogger(__name__)


class UnknownService(KeyError):
    pass


class Supervisor:
    def __init__(self, config_path: Path, log_dir: Path,
                 make_service: Callable[[ServiceSpec, Path], Service] | None = None) -> None:
        self.config_path = Path(config_path)
        self.log_dir = Path(log_dir)
        self._make = make_service or (lambda spec, d: Service(spec, d))
        self._lock = threading.RLock()
        self._specs: list[ServiceSpec] = []
        self._services: dict[str, Service] = {}
        self._dups: dict[str, str] = {}
        self.config_error = ""

    # ---- list file --------------------------------------------------------

    def reload(self) -> dict:
        """Read services.toml and apply only what changed. On a bad file, keep everything as is."""
        try:
            specs = config.load(self.config_path)
        except ConfigError as e:
            with self._lock:
                self.config_error = str(e)
            log.error("%s", e)
            return {"ok": False, "error": str(e), "added": [], "removed": [], "restarted": []}
        return {"ok": True, "error": "", **self.apply(specs)}

    def apply(self, specs: list[ServiceSpec]) -> dict:
        with self._lock:
            d = config.diff(self._specs, specs)
            self._specs = specs
            old_dups, self._dups = self._dups, ports.find_duplicates(specs)
            self.config_error = ""

            for name in d.removed:
                self._services.pop(name).close()
            for spec in d.meta_only:
                self._services[spec.name].spec = spec

            restarted = []
            for spec in d.restart:
                svc = self._services[spec.name]
                # A service the user stopped stays stopped; one that was up, or broken, gets another try.
                again = svc.active or (svc.state == "error" and spec.autostart)
                svc.stop()
                svc.spec = spec
                if again:
                    self._start(svc)
                    restarted.append(spec.name)

            # Unchanged entries whose port clash was resolved by editing the other entry.
            for name in old_dups.keys() - self._dups.keys() - set(restarted) - set(d.removed):
                svc = self._services[name]
                if svc.state == "error" and svc.spec.autostart:
                    self._start(svc)
                    restarted.append(name)

            for spec in d.added:
                svc = self._make(spec, self.log_dir)
                self._services[spec.name] = svc
                if spec.autostart:
                    self._start(svc)

            # Keep the file's order for the portal.
            self._services = {s.name: self._services[s.name] for s in specs}
            return {"added": [s.name for s in d.added], "removed": d.removed, "restarted": restarted}

    # ---- per-service actions ----------------------------------------------

    def start(self, name: str) -> None:
        with self._lock:
            self._start(self._get(name))

    def stop(self, name: str) -> None:
        with self._lock:
            self._get(name).stop()

    def restart(self, name: str) -> None:
        with self._lock:
            svc = self._get(name)
            svc.stop()
            self._start(svc)

    def restart_all(self) -> list[str]:
        with self._lock:
            names = []
            for svc in self._services.values():
                if svc.state != "stopped":
                    svc.stop()
                    self._start(svc)
                    names.append(svc.spec.name)
            return names

    def shutdown(self) -> None:
        with self._lock:
            for svc in self._services.values():
                svc.close()

    def _start(self, svc: Service) -> None:
        other = self._dups.get(svc.spec.name)
        if other:
            svc.fail(f"포트 {svc.spec.port} 중복 ({other})")
        else:
            svc.start()

    def _get(self, name: str) -> Service:
        try:
            return self._services[name]
        except KeyError:
            raise UnknownService(name) from None

    # ---- portal -----------------------------------------------------------

    def log_path(self, name: str) -> Path:
        with self._lock:
            return self._get(name).writer.path

    def status(self) -> dict:
        with self._lock:
            services = [svc.snapshot() for svc in self._services.values()]
            used = [s.port for s in self._specs]
            error = self.config_error
        counts = {"running": 0, "stopped": 0, "error": 0}
        for s in services:
            counts[s["status"]] += 1
        return {
            "summary": {**counts, "next_free_port": ports.next_free_port(used)},
            "config_error": error,
            "services": services,
        }
