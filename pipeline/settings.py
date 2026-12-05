"""Settings in one place: .env, config.yml and environment variables."""
from __future__ import annotations

import os
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "mandi.duckdb"

# data.gov.in datasets (both published by the Ministry of Agriculture & Farmers Welfare)
# Today's prices for all of India, about 16,000 rows a day. Lower-case field names.
CURRENT_PRICES_RESOURCE = "9ef84268-d588-465a-a308-a864a43d0070"
# Every price since 2006 (83M+ rows), filterable by State, District, Commodity, Arrival_Date.
HISTORY_PRICES_RESOURCE = "35985678-0d79-46b4-9ed6-6f13308a1d24"


def load_dotenv(path: Path = PROJECT_ROOT / ".env") -> None:
    """Read KEY=value lines from .env. Variables already set in the shell win."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        if value:
            os.environ.setdefault(key.strip(), value)


load_dotenv()


def db_path() -> str:
    """Local DuckDB file by default; 'md:<name>' means the MotherDuck cloud copy."""
    path = os.environ.get("DUCKDB_PATH", "").strip()
    if not path:
        return str(DEFAULT_DB_PATH)
    if path.startswith("md:"):
        token = os.environ.get("MOTHERDUCK_TOKEN", "")
        if token:
            # DuckDB's MotherDuck extension reads the lower-case name.
            os.environ.setdefault("motherduck_token", token)
        return path
    return str(Path(path).expanduser().resolve())


def api_key() -> str:
    key = os.environ.get("DATA_GOV_API_KEY", "").strip()
    if not key:
        raise SystemExit(
            "DATA_GOV_API_KEY is not set. Register free at https://data.gov.in, "
            "copy your API key from 'My Account', and put it in .env"
        )
    return key


def load_config() -> dict:
    with open(PROJECT_ROOT / "config.yml") as f:
        return yaml.safe_load(f)
