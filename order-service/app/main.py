from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from opentelemetry import trace

from app.config import HOST, OTEL_SERVICE_NAME, PORT, SERVICE_NAME, SERVICE_VERSION
from app.observability import get_logger, record_span_exception, setup_telemetry
from app.routers.orders import router as orders_router
from app.schemas.order import HealthResponse


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    telemetry = setup_telemetry(application)
    telemetry.logger.info(
        "Order service started with OpenTelemetry enabled.",
        extra={"operation": "service.startup", "status": "started"},
    )
    try:
        yield
    finally:
        telemetry.logger.info(
            "Order service shutting down.",
            extra={"operation": "service.shutdown", "status": "stopped"},
        )
        telemetry.shutdown()


app = FastAPI(
    title=SERVICE_NAME,
    version=SERVICE_VERSION,
    description=(
        "Microservice responsible for creating, querying, and cancelling JellyTrack "
        "cosmetics orders by verifying stock availability with inventory-service over HTTPX."
    ),
    lifespan=lifespan,
)

app.include_router(orders_router)
setup_telemetry(app)


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    current_span = trace.get_current_span()
    if current_span:
        record_span_exception(current_span, exc)
    get_logger().error(
        "Unhandled exception in order-service.",
        exc_info=exc,
        extra={"operation": "http.request", "status": "error"},
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Unexpected internal error in order-service."},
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
