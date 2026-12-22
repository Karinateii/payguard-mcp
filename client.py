import httpx
from mcp.server.mcpserver.exceptions import ToolError


class PayGuardError(ToolError):
    """An error Claude should see and explain to the user, not a crash."""


class PayGuardClient:
    """Talks to a real PayGuard instance over its REST API."""

    def __init__(self, base_url: str, api_key: str):
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"X-API-Key": api_key},
            timeout=15.0,
        )

    async def _request(self, method: str, path: str, **kwargs) -> dict:
        try:
            response = await self._http.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise PayGuardError(f"Could not reach PayGuard: {exc.__class__.__name__}.") from exc
        return self._check(response)

    def _check(self, response: httpx.Response) -> dict:
        if response.status_code == 401:
            raise PayGuardError("PayGuard rejected the API key.")
        if response.status_code == 403:
            raise PayGuardError("This API key is missing the scope for that action.")
        if response.status_code == 404:
            raise PayGuardError("No transaction with that ID.")
        if response.status_code == 429:
            raise PayGuardError("Rate limit reached. Try again shortly.")
        if response.status_code >= 400:
            raise PayGuardError(f"PayGuard returned an error (HTTP {response.status_code}).")
        return response.json()

    async def list_transactions(self, risk_level: str | None = None,
                                review_status: str | None = None,
                                page_size: int = 10) -> dict:
        params: dict = {"pageSize": page_size}
        if risk_level:
            params["riskLevel"] = risk_level
        if review_status:
            params["reviewStatus"] = review_status
        return await self._request("GET", "/api/v1/transactions", params=params)

    async def get_transaction(self, transaction_id: str) -> dict:
        return await self._request("GET", f"/api/v1/transactions/{transaction_id}")

    async def analyze(self, payment: dict) -> dict:
        return await self._request("POST", "/api/v1/transactions/analyze", json=payment)
