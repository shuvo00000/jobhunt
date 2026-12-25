"""Put a backup back: python -m backend.restore data/backups/NAME.zip

Close JobHunt first. What you have now is not deleted, but moved to data/backups.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from jobhunt_core.config import ROOT, load_env

from .services.backup import BadBackup, restore

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    load_env(ROOT / ".env")
    try:
        aside = restore(Path(sys.argv[1]), Path(os.environ.get("JOBHUNT_DB") or ROOT / "jobs.db").resolve())
    except BadBackup as problem:
        sys.exit(f"Nothing was changed. {problem}")
    except PermissionError:
        sys.exit("The database is in use. Close JobHunt and try again.")
    print("The backup is in place." + (f" What you had before is in {aside}" if aside else ""))
