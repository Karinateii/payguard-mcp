"""PayGuard MCP server: lets Claude look up and score payments in PayGuard AI.

Set PAYGUARD_API_KEY (and optionally PAYGUARD_URL) to use a real PayGuard
instance. Without an API key the server runs in demo mode with sample data.
"""

import os
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from client import PayGuardClient, PayGuardError
from demo import DemoClient

RiskLevel = Literal["Low", "Medium", "High", "Critical"]
ReviewStatus = Literal["Pending", "Approved", "Rejected", "Escalated", "AutoApproved"]


def make_client():
    api_key = os.environ.get("PAYGUARD_API_KEY")
    if not api_key:
        return DemoClient()
    base_url = os.environ.get("PAYGUARD_URL", "http://localhost:5054")
    return PayGuardClient(base_url, api_key)


payguard = make_client()

mcp = MCPServer(
    name="payguard",
    instructions=(
        "Tools for PayGuard AI, a fraud and compliance platform for cross-border payments. "
        "Use them to find risky payments, explain why a payment was flagged, and score a new payment. "
        "Risk scores run from 0 to 100. Never invent a score or a risk factor: if a tool returns "
        "nothing, say so."
    ),
)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
async def list_transactions(
    risk_level: RiskLevel | None = None,
    review_status: ReviewStatus | None = None,
    limit: int = 10,
) -> dict:
    """List recent payments with their risk score, risk level and review status.

    Filter by risk_level (for example "High" or "Critical") or review_status
    ("Pending" means a human still has to review it). Use this to answer
    questions like "which payments need review?" or "show critical payments".
    """
    limit = max(1, min(limit, 50))
    return await payguard.list_transactions(risk_level, review_status, limit)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
async def get_transaction(transaction_id: str) -> dict:
    """Get one payment in full, including every risk factor and how much each added to the score.

    Accepts the PayGuard transaction ID or the payment's external ID. Use this
    to explain why a payment was flagged.
    """
    return await payguard.get_transaction(transaction_id)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, idempotentHint=False))
async def analyze_transaction(
    amount: float,
    source_country: str,
    destination_country: str,
    currency: str = "USD",
    sender_id: str | None = None,
    receiver_id: str | None = None,
    external_id: str | None = None,
) -> dict:
    """Score a new payment for fraud and compliance risk.

    Countries are two-letter ISO codes, for example "US" or "NG". Returns a
    risk score from 0 to 100, a risk level, a decision (approve, review or
    reject) and the factors behind it. On a real PayGuard instance this records
    the payment, so only use it when the user asks to score a payment.
    """
    if amount <= 0:
        raise PayGuardError("Amount must be greater than zero.")
    payment = {
        "amount": amount,
        "currency": currency.upper(),
        "sourceCountry": source_country.upper(),
        "destinationCountry": destination_country.upper(),
        "senderId": sender_id,
        "receiverId": receiver_id,
        "externalId": external_id,
    }
    return await payguard.analyze({k: v for k, v in payment.items() if v is not None})


def main():
    mcp.run()


if __name__ == "__main__":
    main()
