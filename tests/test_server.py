import json

import httpx
import pytest
from mcp import Client

import server
from client import PayGuardClient
from demo import DemoClient


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def demo_mode(monkeypatch):
    monkeypatch.setattr(server, "payguard", DemoClient())


def payload(result):
    """The JSON a tool returned, as Claude would receive it."""
    return json.loads(result.content[0].text)


@pytest.mark.anyio
async def test_lists_the_three_tools():
    async with Client(server.mcp) as client:
        tools = {t.name for t in (await client.list_tools()).tools}
    assert tools == {"list_transactions", "get_transaction", "analyze_transaction"}


@pytest.mark.anyio
async def test_filters_by_risk_level():
    async with Client(server.mcp) as client:
        result = await client.call_tool("list_transactions", {"risk_level": "Critical"})
    items = payload(result)["items"]
    assert [t["externalId"] for t in items] == ["demo-txn-101"]


@pytest.mark.anyio
async def test_filters_by_review_status():
    async with Client(server.mcp) as client:
        result = await client.call_tool("list_transactions", {"review_status": "Pending"})
    assert {t["externalId"] for t in payload(result)["items"]} == {"demo-txn-101", "demo-txn-102"}


@pytest.mark.anyio
async def test_get_transaction_returns_factors():
    async with Client(server.mcp) as client:
        result = await client.call_tool("get_transaction", {"transaction_id": "demo-txn-101"})
    txn = payload(result)
    assert txn["riskScore"] == 82
    assert sum(f["scoreContribution"] for f in txn["factors"]) == txn["riskScore"]


@pytest.mark.anyio
async def test_unknown_transaction_is_a_tool_error_not_a_crash():
    async with Client(server.mcp) as client:
        result = await client.call_tool("get_transaction", {"transaction_id": "nope"})
    assert result.is_error
    assert "No transaction with that ID" in result.content[0].text


@pytest.mark.anyio
async def test_analyze_scores_a_large_payment_higher_than_a_small_one():
    async with Client(server.mcp) as client:
        big = payload(await client.call_tool("analyze_transaction", {
            "amount": 15000, "source_country": "us", "destination_country": "ng"}))
        small = payload(await client.call_tool("analyze_transaction", {
            "amount": 120, "source_country": "us", "destination_country": "ng"}))
    assert big["riskScore"] > small["riskScore"]
    assert big["sourceCountry"] == "US"


@pytest.mark.anyio
async def test_analyze_rejects_a_non_positive_amount():
    async with Client(server.mcp) as client:
        result = await client.call_tool("analyze_transaction", {
            "amount": 0, "source_country": "US", "destination_country": "NG"})
    assert result.is_error
    assert "greater than zero" in result.content[0].text


@pytest.mark.anyio
async def test_real_client_sends_api_key_and_maps_errors():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["key"] = request.headers.get("X-API-Key")
        seen["path"] = request.url.path
        return httpx.Response(401)

    client = PayGuardClient("https://payguard.example", "pg_live_test")
    client._http = httpx.AsyncClient(base_url="https://payguard.example",
                                     headers={"X-API-Key": "pg_live_test"},
                                     transport=httpx.MockTransport(handler))
    with pytest.raises(Exception, match="rejected the API key"):
        await client.get_transaction("abc")
    assert seen == {"key": "pg_live_test", "path": "/api/v1/transactions/abc"}


@pytest.mark.anyio
async def test_real_client_turns_a_network_failure_into_a_readable_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    client = PayGuardClient("https://payguard.example", "pg_live_test")
    client._http = httpx.AsyncClient(base_url="https://payguard.example",
                                     transport=httpx.MockTransport(handler))
    with pytest.raises(Exception, match="Could not reach PayGuard"):
        await client.list_transactions()


@pytest.mark.anyio
async def test_demo_scoring_uses_the_same_rule_weights_as_the_sample_data():
    async with Client(server.mcp) as client:
        scored = payload(await client.call_tool("analyze_transaction", {
            "amount": 12500, "source_country": "US", "destination_country": "NG"}))
        stored = payload(await client.call_tool("get_transaction", {"transaction_id": "demo-txn-101"}))
    weight = lambda t: {f["rule"]: f["scoreContribution"] for f in t["factors"]}["HIGH_VALUE"]
    assert weight(scored) == weight(stored)
