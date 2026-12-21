"""Runs the real launcher process and drives it over HTTP."""
import http.client
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.helpers import PY, free_port, pid_alive, py_cmd, wait_for
from tests.test_service import http_ok
from tests.test_supervisor import entry

ROOT = Path(__file__).resolve().parent.parent


class LauncherProcessTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.cfg = self.tmp / "services.toml"
        self.portal = free_port()
        self.procs = []

    def tearDown(self):
        for p in self.procs:
            p.kill()
            p.wait()

    def launch(self) -> subprocess.Popen:
        p = subprocess.Popen([PY, "-m", "launcher", "--config", str(self.cfg), "--portal-port", str(self.portal)],
                             cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.procs.append(p)
        return p

    def api(self, method, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.portal, timeout=15)
        conn.request(method, path)
        r = conn.getresponse()
        data = json.loads(r.read())
        conn.close()
        return data

    def status(self):
        try:
            return {s["name"]: s for s in self.api("GET", "/api/status")["services"]}
        except OSError:
            return None

    def test_hard_kill_leaves_no_service_processes(self):
        pidfile = self.tmp / "gc.pid"
        port = free_port()
        self.cfg.write_text(entry("web", port) + entry("tree", free_port(), cmd=py_cmd("spawner.py", str(pidfile))),
                            encoding="utf-8")
        launcher = self.launch()
        wait_for(lambda: http_ok(port), timeout=20)
        grandchild = int(wait_for(lambda: pidfile.exists() and pidfile.read_text()))

        # Adding a service is one entry plus one reload; running services keep their PIDs.
        before = self.status()["web"]["pid"]
        extra = free_port()
        self.cfg.write_text(self.cfg.read_text(encoding="utf-8") + entry("extra", extra), encoding="utf-8")
        self.assertEqual(self.api("POST", "/api/reload")["added"], ["extra"])
        wait_for(lambda: http_ok(extra))
        services = self.status()
        self.assertEqual(services["web"]["pid"], before)
        pids = [s["pid"] for s in services.values()] + [grandchild]

        launcher.kill()  # TerminateProcess: no cleanup code runs in the launcher
        launcher.wait()
        wait_for(lambda: not any(pid_alive(p) for p in pids), timeout=10)
        self.assertFalse(http_ok(port))

    def test_second_launcher_exits(self):
        self.cfg.write_text("", encoding="utf-8")
        self.launch()
        wait_for(lambda: self.status() is not None, timeout=20)
        second = self.launch()
        self.assertEqual(second.wait(20), 1)
        self.assertIn("이미 실행 중", (self.tmp / "logs" / "_launcher.log").read_text(encoding="utf-8"))

    def test_first_run_copies_example(self):
        shutil.copyfile(ROOT / "services.example.toml", self.tmp / "services.example.toml")
        self.launch()
        wait_for(lambda: self.status() is not None, timeout=20)
        self.assertTrue(self.cfg.exists())


if __name__ == "__main__":
    unittest.main()
