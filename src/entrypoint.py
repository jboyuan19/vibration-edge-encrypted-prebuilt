"""M590D 启动包装 — 捕获错误，优先写日志文件，失败则输出到 stderr"""
import sys
import traceback
import os
import time

LOG_FILE = "/app/data/startup.log"


def _log(msg: str) -> None:
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        with open(LOG_FILE, "a") as f:
            f.write(msg + "\n")
            f.flush()
    except Exception:
        sys.stderr.write(msg + "\n")
        sys.stderr.flush()


if __name__ == "__main__":
    try:
        _log(f"START {time.strftime('%Y-%m-%dT%H:%M:%S')} "
             f"Python={sys.version.split()[0]} UID={os.getuid()}")

        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from src.main import main
        main()
    except Exception:
        _log(f"CRASH {time.strftime('%Y-%m-%dT%H:%M:%S')}\n{traceback.format_exc()}")
        sys.exit(1)
