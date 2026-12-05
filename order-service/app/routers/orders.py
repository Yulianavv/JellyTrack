import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status

from app.clients.inventory_client import (
    InsufficientStockError,
    InventoryClient,
    InventoryClientError,
    InventoryServiceUnavailableError,
    ProductNotFoundError,
    SimulatedInventoryServiceError,
)
from app.config import HTTP_TIMEOUT_SECONDS, INVENTORY_SERVICE_URL
from app.observability import (
    get_logger,
    get_tracer,
    record_operation_metrics,
    record_span_exception,
)
from app.repositories.order_repository import OrderRepository
from app.schemas.order import OrderCreateRequest, OrderResponse
from app.services.order_service import (
    OrderAlreadyCancelledError,
    OrderNotFoundError,
    OrderService,
)


router = APIRouter(prefix="/orders", tags=["Orders"])

_repository = OrderRepository()
_inventory_client = InventoryClient(
    base_url=INVENTORY_SERVICE_URL,
    timeout_seconds=HTTP_TIMEOUT_SECONDS,
)
_service = OrderService(
    repository=_repository,
    inventory_client=_inventory_client,
)


def get_order_service() -> OrderService:
    return _service


@router.post(
    "",
    response_model=OrderResponse,
    status_code=status.HTTP_200_OK,
    summary="Create and confirm a cosmetics order",
    description=(
        "Checks product availability in inventory-service via HTTPX before reserving "
        "stock and confirming the order. Supports controlled error (500) and 3-second "
        "latency simulation via Pydantic-validated parameters."
    ),
    responses={
        200: {"description": "Order confirmed successfully."},
        404: {"description": "Requested product SKU not found in inventory."},
        409: {"description": "Insufficient stock for one or more requested items."},
        500: {"description": "Simulated or unexpected internal server error."},
        503: {"description": "Inventory service is unavailable."},
    },
)
async def create_order(
    payload: OrderCreateRequest,
    service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    operation = "order.create"
    order_id = f"ORD-{uuid4()}"
    primary_item = payload.items[0]
    total_quantity = sum(item.quantity for item in payload.items)
    start_time = time.perf_counter()
    logger = get_logger()

    with get_tracer().start_as_current_span(operation) as span:
        span.set_attribute("order.id", order_id)
        span.set_attribute("order.items_count", len(payload.items))
        span.set_attribute("simulation.error", payload.simulation.simulate_error)
        span.set_attribute("simulation.latency", payload.simulation.simulate_latency)

        try:
            order = await service.create_order(payload, order_id=order_id)
        except ProductNotFoundError as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            record_span_exception(span, exc)
            record_operation_metrics(
                operation=operation,
                status_label="not_found",
                http_status_code=status.HTTP_404_NOT_FOUND,
                duration_ms=duration_ms,
                error_type="product_not_found",
            )
            logger.warning(
                "Order rejected because product SKU was not found in inventory.",
                extra={
                    "operation": operation,
                    "order_id": order_id,
                    "product_id": primary_item.sku,
                    "quantity": total_quantity,
                    "status": "not_found",
                    "duration_ms": duration_ms,
                },
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        except InsufficientStockError as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            record_span_exception(span, exc)
            record_operation_metrics(
                operation=operation,
                status_label="insufficient_stock",
                http_status_code=status.HTTP_409_CONFLICT,
                duration_ms=duration_ms,
                error_type="insufficient_stock",
            )
            logger.warning(
                "Order rejected due to insufficient inventory stock.",
                extra={
                    "operation": operation,
                    "order_id": order_id,
                    "product_id": primary_item.sku,
                    "quantity": total_quantity,
                    "status": "insufficient_stock",
                    "duration_ms": duration_ms,
                },
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from exc
        except SimulatedInventoryServiceError as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            record_span_exception(span, exc)
            record_operation_metrics(
                operation=operation,
                status_label="error",
                http_status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                duration_ms=duration_ms,
                error_type="simulated_error",
            )
            logger.error(
                "Order failed due to simulated internal error from inventory-service.",
                extra={
                    "operation": operation,
                    "order_id": order_id,
                    "product_id": primary_item.sku,
                    "quantity": total_quantity,
                    "status": "error",
                    "duration_ms": duration_ms,
                },
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=str(exc),
            ) from exc
        except InventoryServiceUnavailableError as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            record_span_exception(span, exc)
            record_operation_metrics(
                operation=operation,
                status_label="service_unavailable",
                http_status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                duration_ms=duration_ms,
                error_type="inventory_unavailable",
            )
            logger.error(
                "Order failed because inventory-service is unavailable.",
                extra={
                    "operation": operation,
                    "order_id": order_id,
                    "product_id": primary_item.sku,
                    "quantity": total_quantity,
                    "status": "service_unavailable",
                    "duration_ms": duration_ms,
                },
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        except InventoryClientError as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            record_span_exception(span, exc)
            record_operation_metrics(
                operation=operation,
                status_label="bad_gateway",
                http_status_code=status.HTTP_502_BAD_GATEWAY,
                duration_ms=duration_ms,
                error_type="inventory_client_error",
            )
            logger.error(
                "Order failed due to unexpected inventory-service response.",
                extra={
                    "operation": operation,
                    "order_id": order_id,
                    "product_id": primary_item.sku,
                    "quantity": total_quantity,
                    "status": "bad_gateway",
                    "duration_ms": duration_ms,
                },
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=str(exc),
            ) from exc

        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        record_operation_metrics(
            operation=operation,
            status_label="confirmed",
            http_status_code=status.HTTP_200_OK,
            duration_ms=duration_ms,
        )
        logger.info(
            "Order confirmed successfully.",
            extra={
                "operation": operation,
                "order_id": order.order_id,
                "product_id": primary_item.sku,
                "quantity": total_quantity,
                "status": order.status.value,
                "duration_ms": duration_ms,
            },
        )
        return order


@router.get(
    "",
    response_model=list[OrderResponse],
    summary="List all orders",
)
def list_orders(
    service: OrderService = Depends(get_order_service),
) -> list[OrderResponse]:
    operation = "order.list"
    start_time = time.perf_counter()
    logger = get_logger()

    with get_tracer().start_as_current_span(operation):
        orders = service.list_orders()
        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        record_operation_metrics(
            operation=operation,
            status_label="success",
            http_status_code=status.HTTP_200_OK,
            duration_ms=duration_ms,
        )
        logger.info(
            "Listed all orders.",
            extra={
                "operation": operation,
                "quantity": len(orders),
                "status": "success",
                "duration_ms": duration_ms,
            },
        )
        return orders


@router.get(
    "/{order_id}",
    response_model=OrderResponse,
    summary="Get order by ID",
    responses={404: {"description": "Order not found."}},
)
def get_order(
    order_id: str,
    service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    operation = "order.get"
    start_time = time.perf_counter()
    logger = get_logger()

    with get_tracer().start_as_current_span(operation) as span:
        span.set_attribute("order.id", order_id)
        try:
            order = service.get_order(order_id)
        except OrderNotFoundError as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            record_span_exception(span, exc)
            record_operation_metrics(
                operation=operation,
                status_label="not_found",
                http_status_code=status.HTTP_404_NOT_FOUND,
                duration_ms=duration_ms,
                error_type="order_not_found",
            )
            logger.warning(
                "Requested order was not found.",
                extra={
                    "operation": operation,
                    "order_id": order_id,
                    "status": "not_found",
                    "duration_ms": duration_ms,
                },
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc

        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        record_operation_metrics(
            operation=operation,
            status_label="success",
            http_status_code=status.HTTP_200_OK,
            duration_ms=duration_ms,
        )
        logger.info(
            "Retrieved order details.",
            extra={
                "operation": operation,
                "order_id": order.order_id,
                "status": order.status.value,
                "duration_ms": duration_ms,
            },
        )
        return order


@router.post(
    "/{order_id}/cancel",
    response_model=OrderResponse,
    summary="Cancel an order and release reserved stock",
    responses={
        404: {"description": "Order not found."},
        409: {"description": "Order is already cancelled."},
        503: {"description": "Inventory service is unavailable."},
    },
)
async def cancel_order(
    order_id: str,
    service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    operation = "order.cancel"
    start_time = time.perf_counter()
    logger = get_logger()

    with get_tracer().start_as_current_span(operation) as span:
        span.set_attribute("order.id", order_id)
        try:
            cancelled = await service.cancel_order(order_id)
        except OrderNotFoundError as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            record_span_exception(span, exc)
            record_operation_metrics(
                operation=operation,
                status_label="not_found",
                http_status_code=status.HTTP_404_NOT_FOUND,
                duration_ms=duration_ms,
                error_type="order_not_found",
            )
            logger.warning(
                "Cannot cancel order because it was not found.",
                extra={
                    "operation": operation,
                    "order_id": order_id,
                    "status": "not_found",
                    "duration_ms": duration_ms,
                },
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        except OrderAlreadyCancelledError as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            record_span_exception(span, exc)
            record_operation_metrics(
                operation=operation,
                status_label="already_cancelled",
                http_status_code=status.HTTP_409_CONFLICT,
                duration_ms=duration_ms,
                error_type="order_already_cancelled",
            )
            logger.warning(
                "Order cancellation rejected because order is already cancelled.",
                extra={
                    "operation": operation,
                    "order_id": order_id,
                    "status": "already_cancelled",
                    "duration_ms": duration_ms,
                },
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from exc
        except SimulatedInventoryServiceError as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            record_span_exception(span, exc)
            record_operation_metrics(
                operation=operation,
                status_label="error",
                http_status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                duration_ms=duration_ms,
                error_type="simulated_error",
            )
            logger.error(
                "Order cancellation failed due to inventory-service error.",
                extra={
                    "operation": operation,
                    "order_id": order_id,
                    "status": "error",
                    "duration_ms": duration_ms,
                },
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=str(exc),
            ) from exc
        except InventoryServiceUnavailableError as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            record_span_exception(span, exc)
            record_operation_metrics(
                operation=operation,
                status_label="service_unavailable",
                http_status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                duration_ms=duration_ms,
                error_type="inventory_unavailable",
            )
            logger.error(
                "Order cancellation failed because inventory-service is unavailable.",
                extra={
                    "operation": operation,
                    "order_id": order_id,
                    "status": "service_unavailable",
                    "duration_ms": duration_ms,
                },
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        except InventoryClientError as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            record_span_exception(span, exc)
            record_operation_metrics(
                operation=operation,
                status_label="bad_gateway",
                http_status_code=status.HTTP_502_BAD_GATEWAY,
                duration_ms=duration_ms,
                error_type="inventory_client_error",
            )
            logger.error(
                "Order cancellation failed due to unexpected inventory-service response.",
                extra={
                    "operation": operation,
                    "order_id": order_id,
                    "status": "bad_gateway",
                    "duration_ms": duration_ms,
                },
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=str(exc),
            ) from exc

        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        primary_item = cancelled.items[0]
        total_quantity = sum(item.quantity for item in cancelled.items)
        record_operation_metrics(
            operation=operation,
            status_label="cancelled",
            http_status_code=status.HTTP_200_OK,
            duration_ms=duration_ms,
        )
        logger.info(
            "Order cancelled and inventory stock released.",
            extra={
                "operation": operation,
                "order_id": cancelled.order_id,
                "product_id": primary_item.sku,
                "quantity": total_quantity,
                "status": cancelled.status.value,
                "duration_ms": duration_ms,
            },
        )
        return cancelled
