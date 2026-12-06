"""Tests for the API client. No network: a fake session stands in for data.gov.in."""
from pipeline import api
from pipeline.api import DataGovClient, normalise_record


class FakeResponse:
    def __init__(self, payload=None, status_code=200, bad_json=False):
        self.payload = payload
        self.status_code = status_code
        self.bad_json = bad_json
        self.text = "" if bad_json else str(payload)

    def json(self):
        if self.bad_json:
            raise ValueError("Expecting value")
        return self.payload


class FakeSession:
    """Returns the queued responses in order and records the params it was called with."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append({**params, "_headers": headers or {}})
        return self.responses.pop(0)


def page(records, total):
    return FakeResponse({"status": "ok", "total": total, "records": records})


def test_normalise_current_record():
    # Shape of the current-prices dataset: lower-case names, numbers as numbers
    record = {"state": "Maharashtra", "district": "Pune", "market": "Pune(Khadiki) ",
              "commodity": "Onion", "variety": "Local", "grade": "FAQ",
              "arrival_date": "05/12/2026", "min_price": 1200, "max_price": 2800, "modal_price": 2000}
    row = normalise_record(record)
    assert row["market"] == "Pune(Khadiki) "  # raw stays raw; dbt trims it
    assert row["modal_price"] == "2000"
    assert row["commodity_code"] is None


def test_normalise_history_record():
    # Shape of the history dataset: Title_Case names, prices as text in older years
    record = {"Arrival_Date": "21/03/2006", "Commodity": "Mataki", "Commodity_Code": "93",
              "District": "Nashik", "Grade": "FAQ", "Market": "Malegaon", "Max_Price": "3030",
              "Min_Price": "2862", "Modal_Price": "2862", "State": "Maharashtra", "Variety": "Other"}
    row = normalise_record(record)
    assert row["arrival_date"] == "21/03/2006"
    assert row["commodity_code"] == "93"
    assert row["min_price"] == "2862"


def test_pages_until_total_is_reached(monkeypatch):
    monkeypatch.setattr(api.time, "sleep", lambda _: None)
    first = [{"state": "A", "modal_price": i} for i in range(10)]
    second = [{"state": "A", "modal_price": i} for i in range(10, 15)]
    session = FakeSession([page(first, 15), page(second, 15)])
    client = DataGovClient("key", page_size=10, session=session)

    rows = list(client.iter_records("resource", {"State": "A"}))

    assert len(rows) == 15
    assert [c["offset"] for c in session.calls] == [0, 10]
    assert session.calls[0]["filters[State]"] == "A"


def test_sends_its_own_user_agent(monkeypatch):
    # data.gov.in silently drops requests with Python's default "python-requests" agent
    monkeypatch.setattr(api.time, "sleep", lambda _: None)
    session = FakeSession([page([], 0)])
    list(DataGovClient("key", session=session).iter_records("resource"))
    agent = session.calls[0]["_headers"]["User-Agent"]
    assert agent and not agent.startswith("python-requests")


def test_retries_an_empty_reply(monkeypatch):
    monkeypatch.setattr(api.time, "sleep", lambda _: None)
    session = FakeSession([FakeResponse(bad_json=True), page([{"state": "A"}], 1)])
    client = DataGovClient("key", session=session)

    assert len(list(client.iter_records("resource"))) == 1
    assert len(session.calls) == 2


def test_retries_an_outage_reported_as_an_error_reply(monkeypatch):
    # Seen on 6 Dec 2026: HTTP 200 with status "error" and a 503 page as the message
    monkeypatch.setattr(api.time, "sleep", lambda _: None)
    outage = FakeResponse({"status": "error", "message": "<html><body><h1>503 Service Unavailable</h1>"})
    session = FakeSession([outage, page([{"state": "A"}], 1)])
    client = DataGovClient("key", session=session)

    assert len(list(client.iter_records("resource"))) == 1
    assert len(session.calls) == 2


def test_gives_up_after_max_retries(monkeypatch):
    monkeypatch.setattr(api.time, "sleep", lambda _: None)
    outage = FakeResponse({"status": "error", "message": "503 Service Unavailable"})
    session = FakeSession([outage] * 3)
    client = DataGovClient("key", max_retries=3, session=session)

    try:
        list(client.iter_records("resource"))
        raise AssertionError("expected ApiError")
    except api.ApiError as exc:
        assert "Gave up after 3 attempts" in str(exc) and "503" in str(exc)
    assert len(session.calls) == 3


def test_bad_key_fails_fast(monkeypatch):
    monkeypatch.setattr(api.time, "sleep", lambda _: None)
    session = FakeSession([FakeResponse({"message": "Invalid key"}, status_code=403)])
    client = DataGovClient("wrong", session=session)

    try:
        list(client.iter_records("resource"))
        raise AssertionError("expected ApiError")
    except api.ApiError as exc:
        assert "403" in str(exc)
    assert len(session.calls) == 1
