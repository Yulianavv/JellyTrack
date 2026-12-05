from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from opentelemetry import trace

from app.config import HOST, OTEL_SERVICE_NAME, PORT, SERVICE_NAME, SERVICE_VERSION
from app.observability import get_logger, record_span_exception, setup_telemetry
from app.routers.products import router as products_router
from app.schemas.product import HealthResponse
from app.services.inventory_service import SimulatedInventoryError


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    telemetry = setup_telemetry(application)
    telemetry.logger.info(
        "Inventory service started with OpenTelemetry enabled.",
        extra={"operation": "service.startup", "status": "started"},
    )
    try:
        yield
    finally:
        telemetry.logger.info(
            "Inventory service shutting down.",
            extra={"operation": "service.shutdown", "status": "stopped"},
        )
        telemetry.shutdown()


app = FastAPI(
    title=SERVICE_NAME,
    version=SERVICE_VERSION,
    description=(
        "Microservice responsible for managing the JellyTrack cosmetics catalog "
        "(SHEGLAM, Huda Beauty, Rare Beauty), stock availability checks, and reservations."
    ),
    lifespan=lifespan,
)

app.include_router(products_router)
setup_telemetry(app)


@app.exception_handler(SimulatedInventoryError)
async def simulated_inventory_error_handler(
    request: Request,
    exc: SimulatedInventoryError,
) -> JSONResponse:
    current_span = trace.get_current_span()
    if current_span:
        record_span_exception(current_span, exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": str(exc)},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    current_span = trace.get_current_span()
    if current_span:
        record_span_exception(current_span, exc)
    get_logger().error(
        "Unhandled exception in inventory-service.",
        exc_info=exc,
        extra={"operation": "http.request", "status": "error"},
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Unexpected internal error in inventory-service."},
    )


@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["Health"],
    summary="Service health check",
)
def health_check() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service=OTEL_SERVICE_NAME,
        version=SERVICE_VERSION,
    )


if __name__ == "__main__":
    uvicorn.run("app.main:app", host=HOST, port=PORT, reload=True)
