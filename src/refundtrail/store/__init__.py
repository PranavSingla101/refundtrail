"""The deterministic sample store: category rules, customers and lookups."""

from refundtrail.contracts import Customer
from refundtrail.store.catalog import CATEGORY_RULES, SKU_PREFIXES, make_sku
from refundtrail.store.customers import CUSTOMERS

__all__ = ["CATEGORY_RULES", "CUSTOMERS", "SKU_PREFIXES", "get_customer", "make_sku"]


def get_customer(username: str) -> Customer | None:
    """Return the customer with exactly this username, or None if unknown."""
    return CUSTOMERS.get(username)
