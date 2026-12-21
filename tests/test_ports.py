import socket
import unittest

from launcher.config import ServiceSpec
from launcher.ports import find_duplicates, is_port_free, next_free_port
from tests.helpers import free_port


class PortsTest(unittest.TestCase):
    def test_detects_listener_on_loopback_and_any(self):
        for host in ("127.0.0.1", "0.0.0.0"):
            with self.subTest(host=host), socket.socket() as s:
                s.bind((host, 0))
                s.listen()
                port = s.getsockname()[1]
                self.assertFalse(is_port_free(port))
        self.assertTrue(is_port_free(free_port()))

    def test_find_duplicates(self):
        specs = [ServiceSpec(n, "C:/", "x", p) for n, p in [("a", 1), ("b", 1), ("c", 2)]]
        self.assertEqual(find_duplicates(specs), {"a": "b", "b": "a"})

    def test_next_free_port_skips_used_and_busy(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen()
            busy = s.getsockname()[1]
            self.assertEqual(next_free_port({busy - 1}, busy - 1, busy + 1), busy + 1)
            self.assertIsNone(next_free_port({busy - 1, busy + 1}, busy - 1, busy + 1))


if __name__ == "__main__":
    unittest.main()
