"""Start JobHunt: python -m backend"""

from __future__ import annotations

import argparse
import os
import socket
import sys
from pathlib import Path

import uvicorn

from jobhunt_core.config import ROOT, load_env

from .app import create_app


def build():
    """Used directly by --reload, which needs something it can import."""
    load_env(ROOT / ".env")
    return create_app(Path(os.environ.get("JOBHUNT_DB") or ROOT / "jobs.db"), ROOT / "data" / "sponsor_register.csv")


if __name__ == "__main__":
    if sys.stdout is None:  # started with pythonw, which has no window to write to
        (ROOT / "data").mkdir(exist_ok=True)
        sys.stdout = sys.stderr = open(ROOT / "data" / "jobhunt.log", "w", encoding="utf-8", buffering=1)  # noqa: SIM115  kept open while it runs
    for stream in (sys.stdout, sys.stderr):  # job boards return characters some Windows consoles cannot print
        stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true", help="restart when the Python code changes")
    args = parser.parse_args()
    # Two copies on one database would each think that the other's work had been cut off.
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", args.port)) == 0:
            sys.exit(f"Something is already running at http://127.0.0.1:{args.port}. If it is JobHunt, open that address. Otherwise choose another --port.")
    print(f"JobHunt is starting at http://127.0.0.1:{args.port}")
    # Local only, on purpose: there is no login.
    uvicorn.run("backend.__main__:build", factory=True, host="127.0.0.1", port=args.port, reload=args.reload)
