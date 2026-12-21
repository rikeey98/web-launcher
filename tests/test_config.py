import tempfile
import unittest
from pathlib import Path

from launcher.config import ConfigError, ServiceSpec, diff, load


def write(text: str) -> Path:
    d = Path(tempfile.mkdtemp())
    p = d / "services.toml"
    p.write_text(text, encoding="utf-8")
    return p


class LoadTest(unittest.TestCase):
    def test_reads_all_fields_and_defaults(self):
        p = write(
            '[[service]]\nname = "a"\ndescription = "설명"\ncwd = "sub"\ncmd = "python app.py"\nport = 9001\n'
            '[service.env]\nFOO = "bar"\n'
            '[[service]]\nname = "b"\ncwd = "C:/x"\ncmd = "b.exe"\nport = 9002\nautostart = false\nurl = "http://h/"\n'
        )
        a, b = load(p)
        self.assertEqual(a.name, "a")
        self.assertEqual(a.description, "설명")
        self.assertEqual(Path(a.cwd), (p.parent / "sub").resolve())
        self.assertTrue(a.autostart)
        self.assertEqual(a.env, (("FOO", "bar"),))
        self.assertEqual(a.link, "http://localhost:9001/")
        self.assertFalse(b.autostart)
        self.assertEqual(b.link, "http://h/")

    def test_empty_file_is_empty_list(self):
        self.assertEqual(load(write("")), [])

    def test_errors_name_the_service(self):
        cases = {
            '[[service]]\nname = "a"\ncwd = "."\nport = 1\n': "'cmd'",
            '[[service]]\nname = "a"\ncwd = "."\ncmd = "x"\nport = "9001"\n': "'port'",
            '[[service]]\nname = "a"\ncwd = "."\ncmd = "x"\nport = 70000\n': "포트 범위",
            '[[service]]\nname = "a"\ncwd = "."\ncmd = "x"\nport = 1\nprot = 2\n': "알 수 없는 필드",
            '[[service]]\nname = "a"\ncwd = "."\ncmd = "x"\nport = 1\n[[service]]\nname = "a"\ncwd = "."\ncmd = "y"\nport = 2\n': "중복",
            'name = = "a"': "문법 오류",
        }
        for text, needle in cases.items():
            with self.subTest(needle=needle):
                with self.assertRaises(ConfigError) as cm:
                    load(write(text))
                self.assertIn(needle, str(cm.exception))

    def test_missing_file(self):
        with self.assertRaises(ConfigError):
            load(Path(tempfile.mkdtemp()) / "nope.toml")


def spec(name, **kw):
    base = dict(name=name, cwd="C:/", cmd="x", port=1)
    base.update(kw)
    return ServiceSpec(**base)


class DiffTest(unittest.TestCase):
    def test_classifies_changes(self):
        old = [spec("keep"), spec("gone"), spec("cmd"), spec("desc"), spec("auto")]
        new = [spec("keep"), spec("cmd", cmd="y"), spec("desc", description="d"),
               spec("auto", autostart=False), spec("new")]
        d = diff(old, new)
        self.assertEqual([s.name for s in d.added], ["new"])
        self.assertEqual(d.removed, ["gone"])
        self.assertEqual([s.name for s in d.restart], ["cmd"])
        self.assertEqual(sorted(s.name for s in d.meta_only), ["auto", "desc"])


if __name__ == "__main__":
    unittest.main()
