"""Test service: listens on $PORT. --crash-after N exits 1 after N seconds."""
import argparse
import http.server
import os
import sys
import threading

ap = argparse.ArgumentParser()
ap.add_argument("--crash-after", type=float)
ap.add_argument("--say", default="hello")
args = ap.parse_args()

port = int(os.environ["PORT"])
print(f"{args.say} on {port} pid={os.getpid()}", flush=True)
print("stderr line 한글", file=sys.stderr, flush=True)

if args.crash_after is not None:
    threading.Timer(args.crash_after, lambda: os._exit(1)).start()

http.server.ThreadingHTTPServer(("127.0.0.1", port), http.server.SimpleHTTPRequestHandler).serve_forever()
