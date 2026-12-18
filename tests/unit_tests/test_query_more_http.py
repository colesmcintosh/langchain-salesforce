"""HTTP-level tests for ``query_more`` against the real simple-salesforce client.

The client is built from a fake session ID and instance, and every request goes
through a recording transport adapter instead of the network, so no Salesforce
org or credentials are needed. These tests check where the authenticated request
actually goes, which the mocked-client tests in ``test_tools.py`` cannot.
"""

import json
from typing import Any, List
from urllib.parse import urlsplit

import pytest
import requests
from requests.adapters import BaseAdapter
from simple_salesforce import Salesforce

from langchain_salesforce import SalesforceTool

INSTANCE = "example.my.salesforce.com"
SESSION_ID = "fake-session-id"
NEXT_RECORDS_URL = "/services/data/v59.0/query/01gD0000002HU6KIAW-2000"
PAGE = {"done": True, "totalSize": 2001, "records": [{"Id": "2"}]}


class RecordingAdapter(BaseAdapter):
    """Answers every request with ``PAGE`` and records it; never touches a socket."""

    def __init__(self) -> None:
        super().__init__()
        self.requests: List[requests.PreparedRequest] = []

    def send(
        self, request: requests.PreparedRequest, *args: Any, **kwargs: Any
    ) -> requests.Response:
        self.requests.append(request)
        response = requests.Response()
        response.status_code = 200
        response.headers["Content-Type"] = "application/json"
        response._content = json.dumps(PAGE).encode()
        response.url = request.url or ""
        response.request = request
        return response

    def close(self) -> None:
        pass


@pytest.fixture
def adapter(socket_disabled: None) -> RecordingAdapter:
    """A recording adapter; real sockets are disabled for the whole test."""
    return RecordingAdapter()


@pytest.fixture
def tool(adapter: RecordingAdapter) -> SalesforceTool:
    """A tool wired to a real simple-salesforce client with fake credentials."""
    session = requests.Session()
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    client = Salesforce(instance=INSTANCE, session_id=SESSION_ID, session=session)
    return SalesforceTool(salesforce_client=client)


def test_next_page_request_stays_on_instance(
    tool: SalesforceTool, adapter: RecordingAdapter
) -> None:
    """The next-page GET goes to the configured instance and nowhere else."""
    result = tool.invoke(
        {"operation": "query_more", "next_records_url": NEXT_RECORDS_URL}
    )

    assert result == PAGE
    assert len(adapter.requests) == 1
    request = adapter.requests[0]
    url = urlsplit(request.url or "")
    assert request.method == "GET"
    assert url.scheme == "https"
    assert url.netloc == INSTANCE
    assert url.path == NEXT_RECORDS_URL
    assert url.query == ""
    assert request.headers["Authorization"] == f"Bearer {SESSION_ID}"


@pytest.mark.parametrize(
    "next_records_url",
    [
        "@evil.example/services/data/v59.0/query/01gD0000002HU6KIAW-2000",
        "https://evil.example/services/data/v59.0/query/01gD0000002HU6KIAW-2000",
        "//evil.example/services/data/v59.0/query/01gD0000002HU6KIAW-2000",
        "/services/apexrest/Anything",
        "/services/data/v59.0/sobjects/Account",
        NEXT_RECORDS_URL + "\n",
    ],
)
def test_rejected_input_makes_no_request(
    tool: SalesforceTool, adapter: RecordingAdapter, next_records_url: str
) -> None:
    """Input that fails validation never produces an HTTP request."""
    with pytest.raises(ValueError, match="Invalid nextRecordsUrl"):
        tool.invoke({"operation": "query_more", "next_records_url": next_records_url})

    assert adapter.requests == []
