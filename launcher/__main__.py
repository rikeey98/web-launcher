"""Entry point: pythonw -m launcher [--config services.toml] [--portal-port 9000]."""
from __future__ import annotations

import argparse
import logging
import logging.handlers
import shutil
import sys
import threading
from pathlib import Path

from .logfile import MAX_BYTES
from .portal import make_server
from .supervisor import Supervisor

ROOT = Path(__file__).resolve().parent.parent
log = logging.getLogger("launcher")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="launcher")
    ap.add_argument("--config", type=Path, default=ROOT / "services.toml")
    ap.add_argument("--portal-port", type=int, default=9000)
    ap.add_argument("--log-dir", type=Path)
    args = ap.parse_args(argv)
    config_path = args.config.resolve()
    log_dir = (args.log_dir or config_path.parent / "logs").resolve()

    _setup_logging(log_dir)
    _ensure_config(config_path)

    sup = Supervisor(config_path, log_dir)
    try:
        server = make_server(sup, args.portal_port)
    except OSError as e:
        log.error("포트 %d을(를) 쓸 수 없어 종료합니다. 런처가 이미 실행 중일 수 있습니다. (%s)", args.portal_port, e)
        return 1

    log.info("런처 시작: 포털 http://127.0.0.1:%d, 목록 %s", args.portal_port, config_path)
    try:
        sup.reload()
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        log.info("런처 종료: 서비스를 정리합니다")
        server.server_close()
        sup.shutdown()
    return 0


def _ensure_config(path: Path) -> None:
    """First run: copy services.example.toml so updates never overwrite the user's list."""
    example = path.with_name("services.example.toml")
    if not path.exists() and example.exists():
        shutil.copyfile(example, path)
        log.info("%s이(가) 없어 예시에서 만들었습니다", path.name)


def _setup_logging(log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        log_dir / "_launcher.log", maxBytes=MAX_BYTES, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    if sys.stderr is not None:  # None under pythonw
        root.addHandler(logging.StreamHandler())

    def log_uncaught(exc_type, exc, tb):
        log.critical("처리되지 않은 예외", exc_info=(exc_type, exc, tb))

    sys.excepthook = log_uncaught
    threading.excepthook = lambda a: log_uncaught(a.exc_type, a.exc_value, a.exc_traceback)


if __name__ == "__main__":
    sys.exit(main())
