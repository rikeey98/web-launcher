import tempfile
import unittest
from pathlib import Path

from launcher.logfile import RotatingWriter, backup_path, decode_output, tail


class LogfileTest(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "svc.log"

    def test_lines_are_timestamped_utf8(self):
        w = RotatingWriter(self.path)
        w.write_line("한글 line")
        w.close()
        text = self.path.read_text(encoding="utf-8")
        self.assertRegex(text, r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d 한글 line\n$")

    def test_rotates_and_keeps_one_backup(self):
        w = RotatingWriter(self.path, max_bytes=1000)
        for i in range(500):
            w.write_line(f"line {i:04d} " + "x" * 40)
        w.close()
        self.assertLessEqual(self.path.stat().st_size, 1000)
        self.assertLessEqual(backup_path(self.path).stat().st_size, 1000)
        self.assertEqual(sorted(p.name for p in self.path.parent.iterdir()), ["svc.log", "svc.log.1"])
        self.assertTrue(tail(self.path, 1).endswith("line 0499 " + "x" * 40))

    def test_tail_reaches_into_backup(self):
        w = RotatingWriter(self.path, max_bytes=200)
        for i in range(6):
            w.write_line(f"n{i} " + "y" * 30)
        w.close()
        got = [line.split()[2] for line in tail(self.path, 4).splitlines()]
        self.assertEqual(got, ["n2", "n3", "n4", "n5"])

    def test_tail_missing_file(self):
        self.assertEqual(tail(self.path), "")

    def test_decode_output_falls_back_to_ansi(self):
        self.assertEqual(decode_output("한글".encode("utf-8")), "한글")
        self.assertIsInstance(decode_output("한글".encode("cp949")), str)


if __name__ == "__main__":
    unittest.main()
