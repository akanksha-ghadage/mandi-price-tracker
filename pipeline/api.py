"""Small client for the data.gov.in API.

Things learned by testing the API (Dec 2026):
- Page size is capped by your key. The public sample key returns 10 rows a page;
  a registered key allows much bigger pages.
- Requests sent with Python's default User-Agent ("python-requests/...") are silently
  dropped: they hang until they time out. The client sends its own User-Agent instead.
- Each reply takes a few seconds, and bursts sometimes get an empty or non-JSON reply,
  so every call retries.
- The current-prices dataset uses lower-case field names. The history dataset uses
  Title_Case names and returns prices as text in older years. normalise_record()
  turns both into one shape, with every value as text, so nothing is lost on load.
"""
from __future__ import annotations

import time
from datetime import date
from typing import Dict, Iterator, List, Optional

import requests

from .settings import CURRENT_PRICES_RESOURCE, HISTORY_PRICES_RESOURCE

BASE_URL = "https://api.data.gov.in/resource/{resource_id}"
USER_AGENT = "mandi-price-tracker/1.0"

RAW_FIELDS = [
    "state", "district", "market", "commodity", "commodity_code", "variety", "grade",
    "arrival_date", "min_price", "max_price", "modal_price",
]


class ApiError(RuntimeError):
    pass


def normalise_record(record: dict) -> Dict[str, Optional[str]]:
    """Lower-case the field names and keep every value as text (None stays None)."""
    lowered = {str(k).strip().lower(): v for k, v in record.items()}
    return {field: (None if lowered.get(field) is None else str(lowered[field])) for field in RAW_FIELDS}


class DataGovClient:
    def __init__(
        self,
        api_key: str,
        page_size: int = 1000,
        pause_seconds: float = 0.3,
        max_retries: int = 5,
        session: Optional[requests.Session] = None,
    ):
        self.api_key = api_key
        self.page_size = page_size
        self.pause_seconds = pause_seconds
        self.max_retries = max_retries
        self.session = session or requests.Session()

    def _get(self, resource_id: str, params: dict) -> dict:
        url = BASE_URL.format(resource_id=resource_id)
        last_error: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            try:
                response = self.session.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=60)
                if response.status_code in (401, 403):
                    raise ApiError(f"HTTP {response.status_code}: check DATA_GOV_API_KEY")
                if response.status_code == 200:
                    data = response.json()  # raises ValueError on an empty or HTML reply
                    if str(data.get("status", "ok")).lower() != "error":
                        return data
                    # data.gov.in passes on its own outages this way, e.g. a "503 Service
                    # Unavailable" page as the message, so wait and ask again.
                    last_error = ApiError(f"API error: {str(data.get('message'))[:200]}")
                else:
                    last_error = ApiError(f"HTTP {response.status_code}: {response.text[:200]}")
            except (requests.RequestException, ValueError) as exc:
                last_error = exc
            if attempt < self.max_retries:
                time.sleep(min(2 ** attempt, 30))
        raise ApiError(f"Gave up after {self.max_retries} attempts: {last_error}")

    def iter_records(self, resource_id: str, filters: Optional[Dict[str, str]] = None) -> Iterator[dict]:
        """Yield every record for a query, page by page."""
        offset = 0
        for _ in range(100_000):  # hard stop in case the API ignores the offset
            params = {"api-key": self.api_key, "format": "json", "limit": self.page_size, "offset": offset}
            for field, value in (filters or {}).items():
                params[f"filters[{field}]"] = value
            data = self._get(resource_id, params)
            records = data.get("records") or []
            for record in records:
                yield normalise_record(record)
            offset += len(records)
            total = int(data.get("total") or 0)
            if not records or offset >= total:
                return
            time.sleep(self.pause_seconds)

    def fetch_current_prices(self, state: Optional[str] = None, commodity: Optional[str] = None) -> List[dict]:
        filters = {}
        if state:
            filters["state.keyword"] = state  # this dataset names its state filter 'state.keyword'
        if commodity:
            filters["commodity"] = commodity
        return list(self.iter_records(CURRENT_PRICES_RESOURCE, filters))

    def fetch_history(self, state: str, commodity: str, day: date) -> List[dict]:
        filters = {"State": state, "Commodity": commodity, "Arrival_Date": day.strftime("%d/%m/%Y")}
        return list(self.iter_records(HISTORY_PRICES_RESOURCE, filters))
