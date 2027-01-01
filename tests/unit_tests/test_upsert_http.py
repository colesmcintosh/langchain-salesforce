"""HTTP-level tests for ``upsert`` against the real simple-salesforce client.

They check which record the PATCH addresses, which the mocked-client tests in
``test_tools.py`` cannot. Requests are intercepted by ``responses``.
"""

import pytest
import responses
from simple_salesforce import Salesforce

from langchain_salesforce import SalesforceTool

CONTACT_URL = "https://example.my.salesforce.com/services/data/v59.0/sobjects/Contact"


@pytest.fixture
def tool() -> SalesforceTool:
    """A tool wired to a real simple-salesforce client with fake credentials."""
    client = Salesforce(instance="example.my.salesforce.com", session_id="fake")
    return SalesforceTool(salesforce_client=client)


@pytest.mark.parametrize(
    ("external_id", "encoded"),
    [
        ("abc-123", "abc-123"),
        ("A#1", "A%231"),
        ("A?1", "A%3F1"),
        ("A B", "A%20B"),
        ("A+B", "A%2BB"),
        ("50%", "50%25"),
        ("A%2FB", "A%252FB"),
        ("Müller", "M%C3%BCller"),
    ],
)
@responses.activate
def test_upsert_addresses_the_whole_external_id(
    tool: SalesforceTool, external_id: str, encoded: str
) -> None:
    """Reserved characters stay in the external ID instead of cutting it short."""
    responses.add(responses.PATCH, f"{CONTACT_URL}/Ext__c/{encoded}", status=204)
    record_id = f"Ext__c/{external_id}"

    result = tool.invoke(
        {
            "operation": "upsert",
            "object_name": "Contact",
            "record_id": record_id,
            "record_data": {"LastName": "Doe"},
        }
    )

    assert responses.calls[0].request.url == f"{CONTACT_URL}/Ext__c/{encoded}"
    assert result == {"id": record_id, "success": True, "status_code": 204}
