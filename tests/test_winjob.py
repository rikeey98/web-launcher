import subprocess
import tempfile
import unittest
from pathlib import Path

from launcher.winjob import Job, resume_process
from tests.helpers import FIXTURES, PY, pid_alive, wait_for

CREATE_SUSPENDED = 0x4


class JobTest(unittest.TestCase):
    def _start_tree(self, job: Job) -> tuple[subprocess.Popen, int]:
        pidfile = Path(tempfile.mkdtemp()) / "pid"
        proc = subprocess.Popen(
            ["cmd.exe", "/c", subprocess.list2cmdline([PY, str(FIXTURES / "spawner.py"), str(pidfile)])],
            creationflags=CREATE_SUSPENDED | subprocess.CREATE_NO_WINDOW,
            stdout=subprocess.DEVNULL,
        )
        job.assign(int(proc._handle))
        self.assertTrue(resume_process(int(proc._handle)))
        grandchild = int(wait_for(lambda: pidfile.exists() and pidfile.read_text()))
        return proc, grandchild

    def test_terminate_kills_whole_tree(self):
        job = Job()
        proc, grandchild = self._start_tree(job)
        self.assertTrue(pid_alive(grandchild))
        self.assertGreaterEqual(job.active_processes(), 3)  # cmd.exe (+conhost), spawner, sleeper
        job.terminate()
        proc.wait(5)
        wait_for(lambda: job.active_processes() == 0, 5)
        self.assertFalse(pid_alive(grandchild))
        job.close()

    def test_close_kills_whole_tree(self):
        job = Job()
        proc, grandchild = self._start_tree(job)
        job.close()
        proc.wait(5)
        wait_for(lambda: not pid_alive(grandchild), 5)


if __name__ == "__main__":
    unittest.main()
