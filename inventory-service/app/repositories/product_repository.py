from copy import deepcopy
from typing import Any

from app.data.catalog import SEED_CATALOG


class ProductRepository:
    def __init__(self, initial_products: list[dict[str, Any]] | None = None) -> None:
        source = initial_products if initial_products is not None else SEED_CATALOG
        self._products: dict[str, dict[str, Any]] = {
            item["sku"]: deepcopy(item) for item in source
        }

    def list_all(self, brand: str | None = None) -> list[dict[str, Any]]:
        products = list(self._products.values())
        if brand is not None:
            normalized_brand = brand.strip().lower()
            products = [
                product
                for product in products
                if product["brand"].lower() == normalized_brand
            ]
        return [deepcopy(product) for product in products]

    def get_by_sku(self, sku: str) -> dict[str, Any] | None:
        product = self._products.get(sku)
        return deepcopy(product) if product is not None else None

    def update_stock(self, sku: str, new_stock: int) -> dict[str, Any] | None:
        product = self._products.get(sku)
        if product is None:
            return None
        product["stock"] = new_stock
        return deepcopy(product)
