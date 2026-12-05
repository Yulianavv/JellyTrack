import os


SERVICE_NAME: str = "JellyTrack Order Service"
OTEL_SERVICE_NAME: str = os.getenv("OTEL_SERVICE_NAME", "order-service")
SERVICE_VERSION: str = "0.3.0"
DEPLOYMENT_ENVIRONMENT: str = os.getenv("DEPLOYMENT_ENVIRONMENT", "academic")
HOST: str = os.getenv("ORDER_SERVICE_HOST", "127.0.0.1")
PORT: int = int(os.getenv("ORDER_SERVICE_PORT", "8000"))
INVENTORY_SERVICE_URL: str = os.getenv(
    "INVENTORY_SERVICE_URL",
    "http://127.0.0.1:8001",
)
HTTP_TIMEOUT_SECONDS: float = float(os.getenv("HTTP_TIMEOUT_SECONDS", "10.0"))
OTEL_EXPORTER_OTLP_ENDPOINT: str = os.getenv(
    "OTEL_EXPORTER_OTLP_ENDPOINT",
    "http://localhost:4318",
)
OTEL_METRIC_EXPORT_INTERVAL_MS: int = int(
    os.getenv("OTEL_METRIC_EXPORT_INTERVAL_MS", "5000")
)
