import re
import socket
import tempfile
import unittest
import urllib.request
from pathlib import Path

from launcher.config import ServiceSpec
from launcher.logfile import tail
from launcher.service import Service
from tests.helpers import FIXTURES, PY, free_port, kill_pid, pid_alive, py_cmd, wait_for


def http_ok(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1) as r:
            return r.status == 200
    except OSError:
        return False


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.services = []

    def tearDown(self):
        for s in self.services:
            s.close()

    def make(self, cmd: str, port: int | None = None, **kw) -> Service:
        port = port or free_port()
        spec = ServiceSpec(name=f"svc{len(self.services)}", cwd=str(FIXTURES), cmd=cmd, port=port,
                           env=(("PYTHON", PY),))
        kw = {"min_uptime": 2, "max_failures": 3, "backoff": (0.1, 0.2), "port_grace": 0.5, **kw}
        svc = Service(spec, self.tmp, **kw)
        self.services.append(svc)
        return svc

    def service_pid(self, svc: Service, after: int = 0) -> int:
        def find():
            pids = re.findall(r"pid=(\d+)", tail(svc.writer.path, 500))
            return int(pids[-1]) if len(pids) > after else None
        return wait_for(find)

    def test_runs_with_port_env_and_logs_both_streams(self):
        svc = self.make(py_cmd("http_service.py"))
        svc.start()
        wait_for(lambda: http_ok(svc.spec.port))
        self.assertEqual(svc.snapshot()["status"], "running")
        wait_for(lambda: "stderr line 한글" in tail(svc.writer.path))
        self.assertIn(f"hello on {svc.spec.port}", tail(svc.writer.path))

    def test_bat_and_cmd_chain(self):
        svc = self.make("echo.bat")
        svc.start()
        wait_for(lambda: http_ok(svc.spec.port))
        self.assertIn("from-bat", tail(svc.writer.path))

    def test_restarts_after_kill(self):
        svc = self.make(py_cmd("http_service.py"))
        svc.start()
        wait_for(lambda: http_ok(svc.spec.port))
        first = self.service_pid(svc)
        kill_pid(first)
        second = self.service_pid(svc, after=1)
        self.assertNotEqual(first, second)
        wait_for(lambda: http_ok(svc.spec.port))
        self.assertEqual(svc.snapshot()["restarts"], 1)

    def test_gives_up_after_consecutive_failures(self):
        svc = self.make(py_cmd("-c", "import sys; sys.exit(3)"))
        svc.start()
        wait_for(lambda: svc.state == "error")
        snap = svc.snapshot()
        self.assertIn("연속 3회 실패", snap["reason"])
        self.assertIn("종료 코드 3", snap["reason"])

    def test_missing_cwd_counts_as_failure(self):
        svc = self.make("x.exe")
        svc.spec = ServiceSpec(name=svc.spec.name, cwd=str(self.tmp / "nope"), cmd="x.exe", port=svc.spec.port)
        svc.start()
        wait_for(lambda: svc.state == "error")

    def test_long_uptime_resets_failures(self):
        svc = self.make(py_cmd("http_service.py", "--crash-after", "0.6"), min_uptime=0.5, max_failures=2)
        svc.start()
        wait_for(lambda: svc.snapshot()["restarts"] >= 3, timeout=15)
        self.assertNotEqual(svc.state, "error")

    def test_stop_kills_tree_and_is_not_restarted(self):
        pidfile = self.tmp / "gc.pid"
        svc = self.make(py_cmd("spawner.py", str(pidfile)))
        svc.start()
        grandchild = int(wait_for(lambda: pidfile.exists() and pidfile.read_text()))
        svc.stop()
        wait_for(lambda: not pid_alive(grandchild))
        self.assertEqual(svc.snapshot()["status"], "stopped")
        self.assertIsNone(svc.snapshot()["pid"])
        import time; time.sleep(0.5)
        self.assertEqual(svc.state, "stopped")

    def test_stop_returns_after_whole_tree_is_gone(self):
        pidfile = self.tmp / "gc.pid"
        svc = self.make(py_cmd("spawner.py", str(pidfile)))
        svc.start()
        grandchild = int(wait_for(lambda: pidfile.exists() and pidfile.read_text()))
        svc.stop()
        self.assertFalse(pid_alive(grandchild))  # no wait_for: a restart right now must find the port free

    def test_start_waits_for_port_to_be_released(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        svc = self.make(py_cmd("http_service.py"), port=port, port_grace=5)
        svc.start()
        import threading; threading.Timer(1, s.close).start()
        wait_for(lambda: http_ok(port))
        self.assertEqual(svc.snapshot()["status"], "running")

    def test_busy_port_is_error_without_launch(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen()
            svc = self.make(py_cmd("http_service.py"), port=s.getsockname()[1])
            svc.start()
            wait_for(lambda: svc.state == "error")
            self.assertIn("다른 프로그램", svc.snapshot()["reason"])
            self.assertNotIn("시작 (pid", tail(svc.writer.path))

    def test_start_from_error_retries(self):
        svc = self.make(py_cmd("-c", "import sys; sys.exit(1)"))
        svc.start()
        wait_for(lambda: svc.state == "error")
        svc.spec = ServiceSpec(name=svc.spec.name, cwd=svc.spec.cwd, cmd=py_cmd("http_service.py"),
                               port=svc.spec.port)
        svc.start()
        wait_for(lambda: http_ok(svc.spec.port))
        self.assertEqual(svc.snapshot()["reason"], "")


if __name__ == "__main__":
    unittest.main()
