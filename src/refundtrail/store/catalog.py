"""Category rules (policy section 2) and deterministic SKUs."""

from collections.abc import Mapping
from types import MappingProxyType

from refundtrail.contracts import Category, CategoryRule

_C = Category

CATEGORY_RULES: Mapping[Category, CategoryRule] = MappingProxyType(
    {
        _C.BOOKS_STATIONERY: CategoryRule(
            category=_C.BOOKS_STATIONERY,
            window_days=30,
            restocking_fee_bps=0,
            damage_window_days=60,
            refundable=True,
        ),
        _C.BAGS_HOME: CategoryRule(
            category=_C.BAGS_HOME,
            window_days=30,
            restocking_fee_bps=0,
            damage_window_days=60,
            refundable=True,
        ),
        _C.CLOTHING_FOOTWEAR: CategoryRule(
            category=_C.CLOTHING_FOOTWEAR,
            window_days=30,
            restocking_fee_bps=0,
            damage_window_days=60,
            refundable=True,
        ),
        _C.ELECTRONICS: CategoryRule(
            category=_C.ELECTRONICS,
            window_days=15,
            restocking_fee_bps=1000,
            damage_window_days=60,
            refundable=True,
        ),
        # Groceries are only returnable through the damage exception (rule 9).
        _C.GROCERY: CategoryRule(
            category=_C.GROCERY,
            window_days=None,
            restocking_fee_bps=0,
            damage_window_days=7,
            refundable=True,
        ),
        _C.GIFT_CARD: CategoryRule(
            category=_C.GIFT_CARD,
            window_days=None,
            restocking_fee_bps=0,
            damage_window_days=None,
            refundable=False,
        ),
    }
)

SKU_PREFIXES: Mapping[Category, str] = MappingProxyType(
    {
        _C.BOOKS_STATIONERY: "BKS",
        _C.BAGS_HOME: "BAG",
        _C.CLOTHING_FOOTWEAR: "CLO",
        _C.ELECTRONICS: "ELE",
        _C.GROCERY: "GRO",
        _C.GIFT_CARD: "GFT",
    }
)


def make_sku(category: Category, name: str) -> str:
    """Build a SKU like `BKS-BOOK` or `BAG-WATER_BOTTLE` from category and item name."""
    return f"{SKU_PREFIXES[category]}-{name.upper()}"
