"""Entry point for Parul's Hayagriva — FET Teaching Hours Workload Application."""

from __future__ import annotations

import argparse
import threading
import webbrowser
from pathlib import Path

from backend.server import run_server


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Parul's Hayagriva — FET Weekly Teaching Workload Engine"
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="HTTP port (default: 8000)")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Start server without automatically opening the browser",
    )
    args = parser.parse_args()

    if not args.no_browser:
        url = f"http://{args.host}:{args.port}"
        threading.Timer(0.9, lambda: webbrowser.open(url)).start()

    run_server(host=args.host, port=args.port, base_dir=Path(__file__).resolve().parent)


if __name__ == "__main__":
    main()
