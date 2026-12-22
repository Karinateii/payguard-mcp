"""Demo mode: the same interface as PayGuardClient, backed by sample data.

The scoring in `analyze` is a small illustrative rule set written for this
demo. It is not PayGuard's real scoring model.
"""

import uuid
from datetime import datetime, timezone

from client import PayGuardError


def _factor(category, rule, description, score, severity):
    return {"category": category, "rule": rule, "description": description,
            "scoreContribution": score, "severity": severity}


def _txn(tid, ext, amount, cur, src, dst, score, level, decision, review, explanation, factors, created):
    return {
        "transactionId": tid, "externalId": ext, "type": "Remittance", "status": "Completed",
        "amount": amount, "currency": cur, "destinationAmount": None, "destinationCurrency": "",
        "sourceCountry": src, "destinationCountry": dst,
        "senderId": f"sender-{ext[-3:]}", "receiverId": f"receiver-{ext[-3:]}",
        "riskScore": score, "riskLevel": level, "decision": decision, "reviewStatus": review,
        "explanation": explanation, "factors": factors,
        "createdAt": created, "receivedAt": created, "analyzedAt": created,
    }


SAMPLE_TRANSACTIONS = [
    _txn("3f1c2a9e-0001-4c6b-9d1a-000000000001", "demo-txn-101", 12500, "USD", "US", "NG",
         82, "Critical", "reject", "Pending",
         "Large transfer from a sender seen for the first time today, split across three payments.",
         [_factor("Amount", "HIGH_VALUE", "Amount is above the 10,000 USD review threshold", 30, "High"),
          _factor("Velocity", "STRUCTURING", "Three payments to one receiver within 20 minutes", 35, "Critical"),
          _factor("Customer", "NEW_SENDER", "Sender account created less than 24 hours ago", 17, "Medium")],
         "2026-12-20T09:14:00Z"),
    _txn("3f1c2a9e-0002-4c6b-9d1a-000000000002", "demo-txn-102", 4800, "GBP", "GB", "GH",
         64, "High", "review", "Pending",
         "Amount is far above this sender's usual pattern.",
         [_factor("Behaviour", "AMOUNT_SPIKE", "Amount is 9x the sender's 90-day average", 40, "High"),
          _factor("Time", "ODD_HOURS", "Sent at 03:12 local time", 24, "Medium")],
         "2026-12-20T03:12:00Z"),
    _txn("3f1c2a9e-0003-4c6b-9d1a-000000000003", "demo-txn-103", 950, "EUR", "DE", "KE",
         41, "Medium", "review", "Approved",
         "Receiver was recently linked to a reported account; a reviewer approved it.",
         [_factor("Network", "LINKED_RECEIVER", "Receiver shares a device with a reported account", 41, "Medium")],
         "2026-12-19T15:40:00Z"),
    _txn("3f1c2a9e-0004-4c6b-9d1a-000000000004", "demo-txn-104", 200, "USD", "US", "NG",
         8, "Low", "approve", "AutoApproved",
         "Regular monthly transfer that matches the sender's history.",
         [], "2026-12-19T11:02:00Z"),
    _txn("3f1c2a9e-0005-4c6b-9d1a-000000000005", "demo-txn-105", 7300, "CAD", "CA", "NG",
         58, "High", "review", "Rejected",
         "Several new receivers in one day; a reviewer rejected it.",
         [_factor("Velocity", "MANY_RECEIVERS", "Five new receivers added in 24 hours", 38, "High"),
          _factor("Amount", "ROUND_AMOUNT", "Round amount just under a reporting limit", 20, "Medium")],
         "2026-12-18T17:25:00Z"),
]


def _summary(t: dict) -> dict:
    keys = ["transactionId", "externalId", "amount", "currency", "sourceCountry",
            "destinationCountry", "riskScore", "riskLevel", "reviewStatus", "createdAt", "analyzedAt"]
    return {k: t[k] for k in keys}


def _level(score: int) -> str:
    if score >= 75:
        return "Critical"
    if score >= 50:
        return "High"
    if score >= 25:
        return "Medium"
    return "Low"


class DemoClient:
    """Same methods as PayGuardClient, no network needed."""

    async def list_transactions(self, risk_level: str | None = None,
                                review_status: str | None = None,
                                page_size: int = 10) -> dict:
        items = [t for t in SAMPLE_TRANSACTIONS
                 if (risk_level is None or t["riskLevel"].lower() == risk_level.lower())
                 and (review_status is None or t["reviewStatus"].lower() == review_status.lower())]
        items = [_summary(t) for t in items[:page_size]]
        return {"items": items, "page": 1, "pageSize": page_size, "count": len(items)}

    async def get_transaction(self, transaction_id: str) -> dict:
        for t in SAMPLE_TRANSACTIONS:
            if transaction_id in (t["transactionId"], t["externalId"]):
                return t
        raise PayGuardError("No transaction with that ID.")

    async def analyze(self, payment: dict) -> dict:
        amount = float(payment.get("amount", 0))
        factors = []
        if amount >= 10_000:
            factors.append(_factor("Amount", "HIGH_VALUE",
                                   "Amount is at or above the 10,000 review threshold", 30, "High"))
        elif amount >= 5_000:
            factors.append(_factor("Amount", "ELEVATED_VALUE",
                                   "Amount is above 5,000", 15, "Medium"))
        if amount >= 1_000 and amount % 1_000 == 0:
            factors.append(_factor("Amount", "ROUND_AMOUNT", "Exact round amount", 10, "Low"))
        if payment.get("sourceCountry", "").upper() == payment.get("destinationCountry", "").upper():
            factors.append(_factor("Corridor", "DOMESTIC", "Domestic payment, lower cross-border risk", 0, "Low"))

        score = min(100, sum(f["scoreContribution"] for f in factors))
        level = _level(score)
        decision = {"Low": "approve", "Medium": "review", "High": "review", "Critical": "reject"}[level]
        return {
            "transactionId": str(uuid.uuid4()),
            "externalId": payment.get("externalId") or "demo-new",
            "amount": amount,
            "currency": payment.get("currency") or "USD",
            "sourceCountry": payment.get("sourceCountry", ""),
            "destinationCountry": payment.get("destinationCountry", ""),
            "riskScore": score, "riskLevel": level, "decision": decision,
            "explanation": "Demo scoring only; this payment was not saved. " + (
                "; ".join(f["description"] for f in factors) or "No risk factors found."),
            "factors": factors,
            "analyzedAt": datetime.now(timezone.utc).isoformat(),
            "processingMs": 1,
        }
