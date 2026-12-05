from app.repositories.product_repository import ProductRepository
from app.schemas.product import (
    AvailabilityCheckResponse,
    AvailabilityItemRequest,
    AvailabilityItemResponse,
    ProductResponse,
    StockReleaseResponse,
    StockReservationResponse,
)


class ProductNotFoundError(Exception):
    def __init__(self, sku: str) -> None:
        self.sku = sku
        super().__init__(f"Product with SKU '{sku}' was not found.")


class InsufficientStockError(Exception):
    def __init__(self, sku: str, requested: int, available: int) -> None:
        self.sku = sku
        self.requested = requested
        self.available = available
        super().__init__(
            f"Insufficient stock for SKU '{sku}': requested {requested}, available {available}."
        )


class SimulatedInventoryError(Exception):
    def __init__(self, message: str = "Simulated internal error in inventory-service.") -> None:
        super().__init__(message)


class InventoryService:
    def __init__(self, repository: ProductRepository) -> None:
        self._repository = repository

    def list_products(self, brand: str | None = None) -> list[ProductResponse]:
        products = self._repository.list_all(brand=brand)
        return [ProductResponse(**product) for product in products]

    def get_product(self, sku: str) -> ProductResponse:
        product = self._repository.get_by_sku(sku)
        if product is None:
            raise ProductNotFoundError(sku)
        return ProductResponse(**product)

    def check_availability(
        self,
        items: list[AvailabilityItemRequest],
    ) -> AvailabilityCheckResponse:
        aggregated_quantities: dict[str, int] = {}
        for item in items:
            aggregated_quantities[item.sku] = (
                aggregated_quantities.get(item.sku, 0) + item.quantity
            )

        checked_items: list[AvailabilityItemResponse] = []
        all_available = True

        for sku, requested_quantity in aggregated_quantities.items():
            product = self._repository.get_by_sku(sku)
            if product is None:
                raise ProductNotFoundError(sku)

            available_stock = product["stock"]
            is_available = available_stock >= requested_quantity
            if not is_available:
                all_available = False

            checked_items.append(
                AvailabilityItemResponse(
                    sku=product["sku"],
                    product_name=product["name"],
                    brand=product["brand"],
                    unit_price=float(product["price"]),
                    requested_quantity=requested_quantity,
                    available_stock=available_stock,
                    is_available=is_available,
                )
            )

        return AvailabilityCheckResponse(
            all_available=all_available,
            items=checked_items,
        )

    def reserve_stock(self, sku: str, quantity: int) -> StockReservationResponse:
        product = self._repository.get_by_sku(sku)
        if product is None:
            raise ProductNotFoundError(sku)

        available_stock = product["stock"]
        if available_stock < quantity:
            raise InsufficientStockError(
                sku=sku,
                requested=quantity,
                available=available_stock,
            )

        remaining_stock = available_stock - quantity
        self._repository.update_stock(sku=sku, new_stock=remaining_stock)

        return StockReservationResponse(
            sku=sku,
            reserved_quantity=quantity,
            remaining_stock=remaining_stock,
        )

    def release_stock(self, sku: str, quantity: int) -> StockReleaseResponse:
        product = self._repository.get_by_sku(sku)
        if product is None:
            raise ProductNotFoundError(sku)

        updated_stock = product["stock"] + quantity
        self._repository.update_stock(sku=sku, new_stock=updated_stock)

        return StockReleaseResponse(
            sku=sku,
            released_quantity=quantity,
            current_stock=updated_stock,
        )
