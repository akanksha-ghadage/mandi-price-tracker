"""Run dbt with this project's settings, from any folder.

    python -m pipeline.dbt build
    python -m pipeline.dbt test --select stg_mandi_prices
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import List

from . import settings

DBT_DIR = settings.PROJECT_ROOT / "dbt"


def run_dbt(args: List[str]) -> int:
    env = os.environ.copy()
    env["DUCKDB_PATH"] = settings.db_path()  # absolute path or md:<name>
    dbt_exe = Path(sys.executable).parent / "dbt"
    command = [str(dbt_exe) if dbt_exe.exists() else "dbt", *args,
               "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR)]
    return subprocess.call(command, env=env, cwd=DBT_DIR)


if __name__ == "__main__":
    sys.exit(run_dbt(sys.argv[1:] or ["build"]))
