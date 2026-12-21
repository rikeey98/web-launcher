import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from launcher.portal import make_server
from launcher.supervisor import Supervisor
from tests.helpers import free_port, wait_for
from tests.test_service import http_ok
from tests.test_supervisor import entry, fast


class PortalTest(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.cfg = tmp / "services.toml"
        self.svc_port = free_port()
        self.cfg.write_text(entry("a b", self.svc_port, description="설명"), encoding="utf-8")
        self.sup = Supervisor(self.cfg, tmp / "logs", make_service=fast)
        self.sup.reload()
        self.port = free_port()
        self.server = make_server(self.sup, self.port)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.sup.shutdown()

    def request(self, method, path, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        conn.request(method, path, headers=headers or {})
        r = conn.getresponse()
        body = r.read().decode("utf-8")
        conn.close()
        return r.status, body

    def test_page_and_status(self):
        status, body = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("서비스 런처", body)
        status, body = self.request("GET", "/api/status")
        data = json.loads(body)
        self.assertEqual(data["services"][0]["name"], "a b")
        self.assertEqual(data["services"][0]["description"], "설명")
        self.assertIn("next_free_port", data["summary"])

    def test_actions_and_log(self):
        wait_for(lambda: http_ok(self.svc_port))
        status, body = self.request("POST", "/api/services/a%20b/stop")
        self.assertEqual((status, json.loads(body)["status"]), (200, "stopped"))
        self.assertFalse(http_ok(self.svc_port))
        status, body = self.request("POST", "/api/services/a%20b/start")
        self.assertEqual(json.loads(body)["status"], "running")
        wait_for(lambda: http_ok(self.svc_port))
        status, body = self.request("POST", "/api/services/a%20b/restart")
        self.assertEqual(status, 200)
        status, body = self.request("GET", "/api/services/a%20b/log?lines=50")
        self.assertEqual(status, 200)
        self.assertIn("[launcher] 중지", body)

    def test_reload_and_restart_all(self):
        status, body = self.request("POST", "/api/reload")
        self.assertEqual(json.loads(body), {"ok": True, "error": "", "added": [], "removed": [], "restarted": []})
        status, body = self.request("POST", "/api/restart-all")
        self.assertEqual(json.loads(body)["restarted"], ["a b"])

    def test_unknown_service_is_404(self):
        self.assertEqual(self.request("POST", "/api/services/nope/start")[0], 404)
        self.assertEqual(self.request("GET", "/api/services/nope/log")[0], 404)
        self.assertEqual(self.request("GET", "/nope")[0], 404)

    def test_rejects_foreign_origin_and_host(self):
        status, _ = self.request("POST", "/api/services/a%20b/stop", {"Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        status, _ = self.request("POST", "/api/reload", {"Origin": f"http://localhost:{self.port}"})
        self.assertEqual(status, 200)
        status, _ = self.request("GET", "/api/status", {"Host": f"evil.example:{self.port}"})
        self.assertEqual(status, 403)

    def test_second_server_on_same_port_fails(self):
        with self.assertRaises(OSError):
            make_server(self.sup, self.port)


if __name__ == "__main__":
    unittest.main()
