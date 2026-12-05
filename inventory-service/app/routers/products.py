import asyncio
import time

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.config import ARTIFICIAL_LATENCY_SECONDS
from app.observability import (
    get_logger,
    get_tracer,
    record_operation_metrics,
    record_span_exception,
)
from app.repositories.product_repository import ProductRepository
from app.schemas.product import (
    AvailabilityCheckRequest,
    AvailabilityCheckResponse,
    ProductResponse,
    StockAdjustmentRequest,
    StockReleaseResponse,
    StockReservationResponse,
)
from app.services.inventory_service import (
    InsufficientStockError,
    InventoryService,
    ProductNotFoundError,
    SimulatedInventoryError,
)


router = APIRouter(prefix="/products", tags=["Products"])

_repository = ProductRepository()
_service = InventoryService(repository=_repository)


def get_inventory_service() -> InventoryService:
    return _service


@router.get(
    "",
    response_model=list[ProductResponse],
    summary="List catalog products",
    description="Returns all cosmetics products in inventory, optionally filtered by brand.",
)
def list_products(
    brand: str | None = Query(default=None, description="Filter products by brand name"),
    service: InventoryService = Depends(get_inventory_service),
) -> list[ProductResponse]:
    operation = "inventory.list_products"
    start_time = time.perf_counter()
    logger = get_logger()

    with get_tracer().start_as_current_span(operation) as span:
        if brand is not None:
            span.set_attribute("inventory.filter.brand", brand)

        products = service.list_products(brand=brand)
        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)

        record_operation_metrics(
            operation=operation,
            status_label="success",
            http_status_code=status.HTTP_200_OK,
            duration_ms=duration_ms,
        )
        logger.info(
            "Listed inventory catalog products.",
            extra={
                "operation": operation,
                "quantity": len(products),
                "status": "success",
                "duration_ms": duration_ms,
            },
        )
        return products


@router.post(
    "/availability",
    response_model=AvailabilityCheckResponse,
    summary="Check stock availability for order items",
    description=(
        "Verifies whether all requested SKUs exist and have sufficient stock. "
        "Supports controlled latency and error simulation parameters."
    ),
    responses={
        404: {"description": "One or more requested SKUs were not found."},
        500: {"description": "Simulated internal server error."},
    },
)
async def check_availability(
    payload: AvailabilityCheckRequest,
    service: InventoryService = Depends(get_inventory_service),
) -> AvailabilityCheckResponse:
    operation = "inventory.check_availability"
    start_time = time.perf_counter()
    logger = get_logger()
    primary_item = payload.items[0]

    with get_tracer().start_as_current_span(operation) as span:
        span.set_attribute("inventory.items_count", len(payload.items))
        span.set_attribute("simulation.error", payload.simulation.simulate_error)
        span.set_attribute("simulation.latency", payload.simulation.simulate_latency)

        if payload.simulation.simulate_latency:
            logger.warning(
                "Applying artificial latency during inventory availability check.",
                extra={
                    "operation": operation,
                    "product_id": primary_item.sku,
                    "quantity": primary_item.quantity,
                    "status": "artificial_latency",
                },
            )
            await asyncio.sleep(ARTIFICIAL_LATENCY_SECONDS)

        if payload.simulation.simulate_error:
            exc = SimulatedInventoryError()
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
                "Simulated internal error triggered during availability check.",
                extra={
                    "operation": operation,
                    "product_id": primary_item.sku,
                    "quantity": primary_item.quantity,
                    "status": "error",
                    "duration_ms": duration_ms,
                },
            )
            raise exc

        try:
            result = service.check_availability(payload.items)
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
                "Product SKU not found during availability check.",
                extra={
                    "operation": operation,
                    "product_id": exc.sku,
                    "status": "not_found",
                    "duration_ms": duration_ms,
                },
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc

        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        if result.all_available:
            record_operation_metrics(
                operation=operation,
                status_label="available",
                http_status_code=status.HTTP_200_OK,
                duration_ms=duration_ms,
            )
            logger.info(
                "Inventory availability confirmed for requested items.",
                extra={
                    "operation": operation,
                    "product_id": primary_item.sku,
                    "quantity": primary_item.quantity,
                    "status": "available",
                    "duration_ms": duration_ms,
                },
            )
        else:
            unavailable = next(item for item in result.items if not item.is_available)
            record_operation_metrics(
                operation=operation,
                status_label="insufficient_stock",
                http_status_code=status.HTTP_200_OK,
                duration_ms=duration_ms,
            )
            logger.warning(
                "Insufficient stock detected during availability check.",
                extra={
                    "operation": operation,
                    "product_id": unavailable.sku,
                    "quantity": unavailable.requested_quantity,
                    "status": "insufficient_stock",
                    "duration_ms": duration_ms,
                },
            )

        return result


@router.get(
    "/{sku}",
    response_model=ProductResponse,
    summary="Get product by SKU",
    responses={404: {"description": "Product not found."}},
)
def get_product(
    sku: str,
    service: InventoryService = Depends(get_inventory_service),
) -> ProductResponse:
    operation = "inventory.get_product"
    start_time = time.perf_counter()
    logger = get_logger()

    with get_tracer().start_as_current_span(operation) as span:
        span.set_attribute("inventory.product_id", sku)
        try:
            product = service.get_product(sku)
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
                "Requested product SKU was not found.",
                extra={
                    "operation": operation,
                    "product_id": sku,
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
            "Retrieved product details.",
            extra={
                "operation": operation,
                "product_id": product.sku,
                "quantity": product.stock,
                "status": "success",
                "duration_ms": duration_ms,
            },
        )
        return product


@router.post(
    "/{sku}/reserve",
    response_model=StockReservationResponse,
    summary="Reserve product stock",
    responses={
        404: {"description": "Product not found."},
        409: {"description": "Insufficient stock available."},
    },
)
def reserve_stock(
    sku: str,
    payload: StockAdjustmentRequest,
    service: InventoryService = Depends(get_inventory_service),
) -> StockReservationResponse:
    operation = "inventory.reserve_stock"
    start_time = time.perf_counter()
    logger = get_logger()

    with get_tracer().start_as_current_span(operation) as span:
        span.set_attribute("inventory.product_id", sku)
        span.set_attribute("inventory.quantity", payload.quantity)
        try:
            reservation = service.reserve_stock(sku=sku, quantity=payload.quantity)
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
                "Cannot reserve stock because product SKU was not found.",
                extra={
                    "operation": operation,
                    "product_id": sku,
                    "quantity": payload.quantity,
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
                "Stock reservation rejected due to insufficient stock.",
                extra={
                    "operation": operation,
                    "product_id": sku,
                    "quantity": payload.quantity,
                    "status": "insufficient_stock",
                    "duration_ms": duration_ms,
                },
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from exc

        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        record_operation_metrics(
            operation=operation,
            status_label="reserved",
            http_status_code=status.HTTP_200_OK,
            duration_ms=duration_ms,
        )
        logger.info(
            "Product stock reserved successfully.",
            extra={
                "operation": operation,
                "product_id": sku,
                "quantity": payload.quantity,
                "status": "reserved",
                "duration_ms": duration_ms,
            },
        )
        return reservation


@router.post(
    "/{sku}/release",
    response_model=StockReleaseResponse,
    summary="Release previously reserved stock",
    responses={404: {"description": "Product not found."}},
)
def release_stock(
    sku: str,
    payload: StockAdjustmentRequest,
    service: InventoryService = Depends(get_inventory_service),
) -> StockReleaseResponse:
    operation = "inventory.release_stock"
    start_time = time.perf_counter()
    logger = get_logger()

    with get_tracer().start_as_current_span(operation) as span:
        span.set_attribute("inventory.product_id", sku)
        span.set_attribute("inventory.quantity", payload.quantity)
        try:
            release = service.release_stock(sku=sku, quantity=payload.quantity)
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
                "Cannot release stock because product SKU was not found.",
                extra={
                    "operation": operation,
                    "product_id": sku,
                    "quantity": payload.quantity,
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
            status_label="released",
            http_status_code=status.HTTP_200_OK,
            duration_ms=duration_ms,
        )
        logger.info(
            "Product stock released successfully.",
            extra={
                "operation": operation,
                "product_id": sku,
                "quantity": payload.quantity,
                "status": "released",
                "duration_ms": duration_ms,
            },
        )
        return release
