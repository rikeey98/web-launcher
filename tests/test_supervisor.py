import tempfile
import unittest
from pathlib import Path

from launcher.service import Service
from launcher.supervisor import Supervisor, UnknownService
from tests.helpers import FIXTURES, free_port, py_cmd, wait_for
from tests.test_service import http_ok


def entry(name, port, autostart=True, cmd=None, description=""):
    cmd = cmd or py_cmd("http_service.py", "--say", name)
    return (f'[[service]]\nname = "{name}"\ndescription = "{description}"\ncwd = \'{FIXTURES}\'\n'
            f"cmd = '{cmd}'\nport = {port}\nautostart = {'true' if autostart else 'false'}\n")


def fast(spec, log_dir):
    return Service(spec, log_dir, min_uptime=2, max_failures=3, backoff=(0.1, 0.2))


class SupervisorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.cfg = self.tmp / "services.toml"
        self.sup = Supervisor(self.cfg, self.tmp / "logs", make_service=fast)

    def tearDown(self):
        self.sup.shutdown()

    def write(self, *entries):
        self.cfg.write_text("".join(entries), encoding="utf-8")

    def by_name(self):
        return {s["name"]: s for s in self.sup.status()["services"]}

    def test_autostart_and_summary(self):
        p1, p2 = free_port(), free_port()
        self.write(entry("a", p1), entry("b", p2, autostart=False))
        self.assertTrue(self.sup.reload()["ok"])
        wait_for(lambda: http_ok(p1))
        st = self.sup.status()
        self.assertEqual(st["summary"]["running"], 1)
        self.assertEqual(st["summary"]["stopped"], 1)
        self.assertNotIn(st["summary"]["next_free_port"], (p1, p2))
        self.assertEqual([s["name"] for s in st["services"]], ["a", "b"])

    def test_duplicate_ports_never_launch(self):
        port = free_port()
        self.write(entry("a", port), entry("b", port), entry("c", free_port()))
        self.sup.reload()
        svcs = self.by_name()
        self.assertEqual(svcs["a"]["status"], "error")
        self.assertIn("중복 (b)", svcs["a"]["reason"])
        self.assertIn("중복 (a)", svcs["b"]["reason"])
        self.assertIsNone(svcs["a"]["pid"])
        self.sup.start("a")
        self.assertEqual(self.by_name()["a"]["status"], "error")

    def test_reload_applies_only_the_diff(self):
        pa, pb, pc = free_port(), free_port(), free_port()
        self.write(entry("a", pa), entry("b", pb), entry("gone", free_port()))
        self.sup.reload()
        wait_for(lambda: http_ok(pa) and http_ok(pb))
        pid_a, pid_b = self.by_name()["a"]["pid"], self.by_name()["b"]["pid"]

        self.write(entry("a", pa, description="new text"), entry("b", pb, cmd=py_cmd("http_service.py", "--say", "b2")),
                   entry("c", pc))
        result = self.sup.reload()
        self.assertEqual((result["added"], result["removed"], result["restarted"]), (["c"], ["gone"], ["b"]))
        wait_for(lambda: http_ok(pc) and http_ok(pb))
        svcs = self.by_name()
        self.assertEqual(svcs["a"]["pid"], pid_a)
        self.assertEqual(svcs["a"]["description"], "new text")
        self.assertNotEqual(svcs["b"]["pid"], pid_b)
        self.assertNotIn("gone", svcs)

    def test_user_stopped_service_stays_stopped_on_reload(self):
        port = free_port()
        self.write(entry("a", port))
        self.sup.reload()
        self.sup.stop("a")
        self.write(entry("a", port, cmd=py_cmd("http_service.py", "--say", "x")))
        self.assertEqual(self.sup.reload()["restarted"], [])
        self.assertEqual(self.by_name()["a"]["status"], "stopped")

    def test_fixing_duplicate_port_starts_service(self):
        port = free_port()
        self.write(entry("a", port), entry("b", port))
        self.sup.reload()
        new = free_port()
        self.write(entry("a", port), entry("b", new))
        self.assertEqual(sorted(self.sup.reload()["restarted"]), ["a", "b"])
        wait_for(lambda: http_ok(port) and http_ok(new))

    def test_bad_file_keeps_running_services(self):
        port = free_port()
        self.write(entry("a", port))
        self.sup.reload()
        wait_for(lambda: http_ok(port))
        self.cfg.write_text("[[service]\n", encoding="utf-8")
        result = self.sup.reload()
        self.assertFalse(result["ok"])
        self.assertIn("문법 오류", self.sup.status()["config_error"])
        self.assertTrue(http_ok(port))

    def test_restart_all_skips_stopped(self):
        pa, pb = free_port(), free_port()
        self.write(entry("a", pa), entry("b", pb))
        self.sup.reload()
        self.sup.stop("b")
        self.assertEqual(self.sup.restart_all(), ["a"])
        self.assertEqual(self.by_name()["b"]["status"], "stopped")

    def test_unknown_name(self):
        self.write()
        self.sup.reload()
        with self.assertRaises(UnknownService):
            self.sup.start("nope")


if __name__ == "__main__":
    unittest.main()
