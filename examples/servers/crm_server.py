"""Sample CRM MCP server over stdio. All data is made-up sample data."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mini_mcp import serve  # noqa: E402

CUSTOMERS = {
    "C-1001": {"customer_id": "C-1001", "name": "Asha Rao", "plan": "Business", "email": "asha@example.com"},
    "C-1002": {"customer_id": "C-1002", "name": "Vikram Shah", "plan": "Starter", "email": "vikram@example.com"},
}

ID_SCHEMA = {"type": "string", "pattern": "^C-[0-9]{4}$", "description": "Customer ID, e.g. C-1001"}

TOOLS = [
    {
        "name": "get_customer",
        "description": "Look up a customer's name and plan by customer ID.",
        "inputSchema": {"type": "object", "properties": {"customer_id": ID_SCHEMA}, "required": ["customer_id"]},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "update_customer_email",
        "description": "Change a customer's email address.",
        "inputSchema": {
            "type": "object",
            "properties": {"customer_id": ID_SCHEMA, "email": {"type": "string", "maxLength": 254}},
            "required": ["customer_id", "email"],
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
    },
    {
        "name": "delete_customer",
        "description": "Permanently delete a customer record.",
        "inputSchema": {"type": "object", "properties": {"customer_id": ID_SCHEMA}, "required": ["customer_id"]},
        "annotations": {"readOnlyHint": False, "destructiveHint": True},
    },
]


def get_customer(customer_id: str) -> dict:
    customer = CUSTOMERS.get(customer_id)
    if customer is None:
        raise ValueError("customer not found")
    return {k: customer[k] for k in ("customer_id", "name", "plan")}


def update_customer_email(customer_id: str, email: str) -> dict:
    get_customer(customer_id)
    return {"customer_id": customer_id, "email": email, "status": "updated"}


def delete_customer(customer_id: str) -> dict:
    get_customer(customer_id)
    return {"customer_id": customer_id, "status": "deleted"}


HANDLERS = {"get_customer": get_customer, "update_customer_email": update_customer_email, "delete_customer": delete_customer}

if __name__ == "__main__":
    serve("sample-crm", "1.0.0", TOOLS, HANDLERS)
