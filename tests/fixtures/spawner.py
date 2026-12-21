"""Test service: starts a grandchild that sleeps, writes its PID to argv[1], then waits."""
import subprocess
import sys
import time

child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
with open(sys.argv[1], "w") as f:
    f.write(str(child.pid))
print(f"spawned {child.pid}", flush=True)
time.sleep(600)
