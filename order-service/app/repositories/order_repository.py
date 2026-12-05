from app.schemas.order import OrderResponse


class OrderRepository:
    def __init__(self) -> None:
        self._orders: dict[str, OrderResponse] = {}

    def save(self, order: OrderResponse) -> OrderResponse:
        self._orders[order.order_id] = order
        return order

    def get_by_id(self, order_id: str) -> OrderResponse | None:
        return self._orders.get(order_id)

    def list_all(self) -> list[OrderResponse]:
        return list(self._orders.values())
