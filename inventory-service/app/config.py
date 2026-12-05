import os


SERVICE_NAME: str = "JellyTrack Inventory Service"
OTEL_SERVICE_NAME: str = os.getenv("OTEL_SERVICE_NAME", "inventory-service")
SERVICE_VERSION: str = "0.3.0"
DEPLOYMENT_ENVIRONMENT: str = os.getenv("DEPLOYMENT_ENVIRONMENT", "academic")
HOST: str = os.getenv("INVENTORY_SERVICE_HOST", "127.0.0.1")
PORT: int = int(os.getenv("INVENTORY_SERVICE_PORT", "8001"))
ARTIFICIAL_LATENCY_SECONDS: float = float(
    os.getenv("ARTIFICIAL_LATENCY_SECONDS", "3.0")
)
OTEL_EXPORTER_OTLP_ENDPOINT: str = os.getenv(
    "OTEL_EXPORTER_OTLP_ENDPOINT",
    "http://localhost:4318",
)
OTEL_METRIC_EXPORT_INTERVAL_MS: int = int(
    os.getenv("OTEL_METRIC_EXPORT_INTERVAL_MS", "5000")
)
