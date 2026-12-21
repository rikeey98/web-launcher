"""One supervised service: launch inside a Job, restart on exit, give up after repeated failures."""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable

from . import ports
from .config import ServiceSpec
from .logfile import RotatingWriter, decode_output
from .winjob import Job, resume_process

log = logging.getLogger(__name__)

CREATE_SUSPENDED = 0x00000004

# python.exe next to the interpreter running the launcher (pythonw.exe under the scheduled task),
# passed to services so a cmd can say "%LAUNCHER_PYTHON%" app.py without python on PATH.
_exe = Path(sys.executable)
LAUNCHER_PYTHON = str(_exe.with_name("python.exe") if _exe.name.lower() == "pythonw.exe" else _exe)

# Internal states. The portal shows three: running, stopped, error.
STOPPED, STARTING, RUNNING, BACKOFF, ERROR = "stopped", "starting", "running", "backoff", "error"
_DISPLAY = {STOPPED: "stopped", STARTING: "running", RUNNING: "running", BACKOFF: "running", ERROR: "error"}


def default_port_check(spec: ServiceSpec) -> str | None:
    return None if ports.is_port_free(spec.port) else f"포트 {spec.port}을(를) 다른 프로그램이 쓰고 있습니다"


class Service:
    def __init__(
        self,
        spec: ServiceSpec,
        log_dir: Path,
        *,
        min_uptime: float = 30.0,
        max_failures: int = 5,
        backoff: tuple[float, float] = (1.0, 30.0),
        port_check: Callable[[ServiceSpec], str | None] = default_port_check,
        port_grace: float = 10.0,
    ) -> None:
        self.spec = spec
        self.min_uptime = min_uptime
        self.max_failures = max_failures
        self.backoff = backoff
        self.port_check = port_check
        self.port_grace = port_grace  # how long a start waits for a busy port before calling it an error
        self.writer = RotatingWriter(Path(log_dir) / f"{spec.name}.log")

        self._lock = threading.RLock()
        self._gen = 0  # bumped by stop/start; a monitor thread exits once its gen is stale
        self._wake = threading.Event()
        self._state = STOPPED
        self._reason = ""
        self._failures = 0
        self._restarts = 0
        self._proc: subprocess.Popen | None = None
        self._job: Job | None = None

    # ---- public API -------------------------------------------------------

    @property
    def state(self) -> str:
        return self._state

    @property
    def active(self) -> bool:
        """Running, or about to be: the launcher intends this service to be up."""
        return self._state in (STARTING, RUNNING, BACKOFF)

    def start(self) -> None:
        with self._lock:
            if self.active:
                return
            self._gen += 1
            self._wake = threading.Event()
            self._failures = 0
            self._reason = ""
            self._state = STARTING
            gen, wake = self._gen, self._wake
        threading.Thread(target=self._monitor, args=(gen, wake), name=f"svc-{self.spec.name}", daemon=True).start()

    def stop(self, reason: str = "") -> None:
        with self._lock:
            self._gen += 1
            self._wake.set()
            self._state = STOPPED
            self._reason = reason
            proc, job = self._proc, self._job
            self._proc = self._job = None
        if job:
            self._event("중지")
            # Wait for the whole tree, not just cmd.exe: the grandchild holding the port
            # (node under npm, for example) can outlive it, and a restart would find the port busy.
            if not _kill(job):
                log.warning("%s: 종료 대기 시간 초과", self.spec.name)
        if proc:
            try:
                proc.wait(1)
            except subprocess.TimeoutExpired:
                pass

    def restart(self) -> None:
        self.stop()
        self.start()

    def fail(self, reason: str) -> None:
        """Mark as error without starting (used for duplicate ports found before launch)."""
        self.stop()
        with self._lock:
            self._state = ERROR
            self._reason = reason
        self._event(f"오류: {reason}")

    def close(self) -> None:
        self.stop()
        self.writer.close()

    def snapshot(self) -> dict:
        with self._lock:
            s = self.spec
            return {
                "name": s.name,
                "description": s.description,
                "cmd": s.cmd,
                "cwd": s.cwd,
                "port": s.port,
                "url": s.link,
                "autostart": s.autostart,
                "status": _DISPLAY[self._state],
                "state": self._state,
                "reason": self._reason,
                "pid": self._proc.pid if self._proc else None,
                "restarts": self._restarts,
            }

    # ---- monitor thread ---------------------------------------------------

    def _monitor(self, gen: int, wake: threading.Event) -> None:
        first = True
        while True:
            if first and not self._await_port(gen, wake):
                return
            with self._lock:
                if gen != self._gen:
                    return
                problem = self.port_check(self.spec)
                if problem and first:
                    self._set_error(problem)
                    return
                proc = None if problem else self._launch()
                started = time.monotonic()
            first = False

            if proc is not None:
                rc = proc.wait()
                uptime = time.monotonic() - started
            else:
                rc, uptime = None, 0.0

            with self._lock:
                if gen != self._gen:
                    return  # stop() already cleaned up
                job, self._proc, self._job = self._job, None, None
            if job:
                _kill(job)  # outside the lock: the portal keeps answering while the tree dies
            with self._lock:
                if gen != self._gen:
                    return
                self._failures = self._failures + 1 if uptime < self.min_uptime else 0
                why = problem or (f"종료 코드 {rc}" if rc is not None else "실행 실패")
                if self._failures >= self.max_failures:
                    self._set_error(f"연속 {self._failures}회 실패 ({why})")
                    return
                delay = min(self.backoff[0] * 2 ** max(self._failures - 1, 0), self.backoff[1])
                self._restarts += 1
                self._state = BACKOFF
                self._reason = why
            self._event(f"종료됨 ({why}), {delay:g}초 뒤 재시작")
            wake.wait(delay)

    def _await_port(self, gen: int, wake: threading.Event) -> bool:
        """Give a just-stopped process a moment to let go of the port. False if stopped meanwhile."""
        deadline = time.monotonic() + self.port_grace
        while self.port_check(self.spec) and time.monotonic() < deadline:
            if wake.wait(0.25):
                return False
        return gen == self._gen

    def _launch(self) -> subprocess.Popen | None:
        """Start the process inside a new Job. Called with the lock held."""
        spec = self.spec
        env = os.environ.copy()
        # Commands like "run.bat" mean the file in cwd. Some shells set this variable, which
        # stops cmd.exe from looking there; the scheduled task does not, so behave the same everywhere.
        env.pop("NODEFAULTCURRENTDIRECTORYINEXEPATH", None)  # os.environ keys are upper-case on Windows
        env.setdefault("LAUNCHER_PYTHON", LAUNCHER_PYTHON)
        env.update(dict(spec.env))
        env["PORT"] = str(spec.port)
        # /s strips only the outer quotes, so spec.cmd reaches cmd.exe exactly as written.
        cmdline = f'cmd.exe /d /s /c "{spec.cmd}"'
        # Suspended until it is inside the Job, so no grandchild can escape the Job (spec C2).
        launched = self._spawn(cmdline, env, suspended=True)
        if launched and not resume_process(int(launched[0]._handle)):
            log.warning("%s: 프로세스 재개 실패, 일반 모드로 다시 실행합니다", spec.name)
            launched[0].kill()
            _kill(launched[1])
            launched[0].wait()
            launched = self._spawn(cmdline, env, suspended=False)
        if not launched:
            return None
        proc, job = launched
        self._proc, self._job = proc, job
        self._state, self._reason = RUNNING, ""
        self._event(f"시작 (pid {proc.pid}, 포트 {spec.port})")
        threading.Thread(target=self._pump, args=(proc,), name=f"log-{spec.name}", daemon=True).start()
        return proc

    def _spawn(self, cmdline: str, env: dict, suspended: bool) -> tuple[subprocess.Popen, Job] | None:
        flags = subprocess.CREATE_NO_WINDOW | (CREATE_SUSPENDED if suspended else 0)
        try:
            proc = subprocess.Popen(
                cmdline, cwd=self.spec.cwd, env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                creationflags=flags,
            )
        except OSError as e:
            self._event(f"실행 실패: {e}")
            return None
        job = Job()
        try:
            job.assign(int(proc._handle))
        except OSError as e:
            log.warning("%s: Job 할당 실패, 하위 프로세스가 남을 수 있습니다: %s", self.spec.name, e)
        return proc, job

    def _pump(self, proc: subprocess.Popen) -> None:
        try:
            for raw in iter(proc.stdout.readline, b""):
                try:
                    self.writer.write_line(decode_output(raw))
                except OSError:
                    log.exception("%s: 로그 쓰기 실패", self.spec.name)
        finally:
            proc.stdout.close()

    def _set_error(self, reason: str) -> None:
        self._state, self._reason = ERROR, reason
        self._event(f"오류: {reason}")

    def _event(self, text: str) -> None:
        try:
            self.writer.write_line(f"[launcher] {text}")
        except OSError:
            pass
        log.info("%s: %s", self.spec.name, text)


def _kill(job: Job, timeout: float = 10.0) -> bool:
    """Terminate every process in the job and wait until they are gone. True if they all exited."""
    try:
        job.terminate()
        deadline = time.monotonic() + timeout
        while job.active_processes():
            if time.monotonic() > deadline:
                return False
            time.sleep(0.05)
        return True
    except OSError:
        return False
    finally:
        job.close()
