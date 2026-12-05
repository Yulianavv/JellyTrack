from datetime import datetime, timezone
from uuid import uuid4

from app.clients.inventory_client import (
    InsufficientStockError,
    InventoryClient,
    InventoryClientError,
)
from app.observability import get_logger
from app.repositories.order_repository import OrderRepository
from app.schemas.order import (
    OrderCreateRequest,
    OrderItemResponse,
    OrderResponse,
    OrderStatus,
)


class OrderNotFoundError(Exception):
    def __init__(self, order_id: str) -> None:
        self.order_id = order_id
        super().__init__(f"Order '{order_id}' was not found.")


class OrderAlreadyCancelledError(Exception):
    def __init__(self, order_id: str) -> None:
        self.order_id = order_id
        super().__init__(f"Order '{order_id}' is already cancelled.")


class OrderService:
    def __init__(
        self,
        repository: OrderRepository,
        inventory_client: InventoryClient,
    ) -> None:
        self._repository = repository
        self._inventory_client = inventory_client

    async def create_order(
        self,
        payload: OrderCreateRequest,
        order_id: str | None = None,
    ) -> OrderResponse:
        resolved_order_id = order_id or f"ORD-{uuid4()}"
        availability = await self._inventory_client.check_availability(
            items=[item.model_dump() for item in payload.items],
            simulation=payload.simulation.model_dump(),
        )

        if not availability["all_available"]:
            unavailable_item = next(
                item for item in availability["items"] if not item["is_available"]
            )
            raise InsufficientStockError(
                f"Insufficient stock for SKU '{unavailable_item['sku']}': "
                f"requested {unavailable_item['requested_quantity']}, "
                f"available {unavailable_item['available_stock']}."
            )

        reserved_items: list[tuple[str, int]] = []
        order_items: list[OrderItemResponse] = []

        try:
            for checked_item in availability["items"]:
                sku = checked_item["sku"]
                quantity = int(checked_item["requested_quantity"])
                await self._inventory_client.reserve_stock(
                    sku=sku,
                    quantity=quantity,
                )
                reserved_items.append((sku, quantity))

                unit_price = float(checked_item["unit_price"])
                subtotal = round(unit_price * quantity, 2)
                order_items.append(
                    OrderItemResponse(
                        sku=sku,
                        product_name=checked_item["product_name"],
                        brand=checked_item["brand"],
                        unit_price=unit_price,
                        quantity=quantity,
                        subtotal=subtotal,
                    )
                )
        except Exception:
            await self._rollback_reservations(resolved_order_id, reserved_items)
            raise

        total_amount = round(sum(item.subtotal for item in order_items), 2)
        order = OrderResponse(
            order_id=resolved_order_id,
            customer_name=payload.customer_name.strip(),
            status=OrderStatus.CONFIRMED,
            items=order_items,
            total_amount=total_amount,
            created_at=datetime.now(timezone.utc),
        )
        return self._repository.save(order)

    def list_orders(self) -> list[OrderResponse]:
        return self._repository.list_all()

    def get_order(self, order_id: str) -> OrderResponse:
        order = self._repository.get_by_id(order_id)
        if order is None:
            raise OrderNotFoundError(order_id)
        return order

    async def cancel_order(self, order_id: str) -> OrderResponse:
        order = self._repository.get_by_id(order_id)
        if order is None:
            raise OrderNotFoundError(order_id)
        if order.status == OrderStatus.CANCELLED:
            raise OrderAlreadyCancelledError(order_id)

        for item in order.items:
            await self._inventory_client.release_stock(
                sku=item.sku,
                quantity=item.quantity,
            )

        cancelled_order = order.model_copy(update={"status": OrderStatus.CANCELLED})
        return self._repository.save(cancelled_order)

    async def _rollback_reservations(
        self,
        order_id: str,
        reserved_items: list[tuple[str, int]],
    ) -> None:
        logger = get_logger()
        for sku, quantity in reversed(reserved_items):
            try:
                await self._inventory_client.release_stock(sku=sku, quantity=quantity)
                logger.warning(
                    "Released reserved stock during compensating rollback.",
                    extra={
                        "operation": "order.rollback",
                        "order_id": order_id,
                        "product_id": sku,
                        "quantity": quantity,
                        "status": "rolled_back",
                    },
                )
            except InventoryClientError as exc:
                logger.error(
                    "Failed to release reserved stock during rollback.",
                    exc_info=exc,
                    extra={
                        "operation": "order.rollback",
                        "order_id": order_id,
                        "product_id": sku,
                        "quantity": quantity,
                        "status": "rollback_failed",
                    },
                )
