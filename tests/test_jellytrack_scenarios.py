import os
import time

import httpx
import pytest


ORDER_SERVICE_URL = os.getenv("ORDER_SERVICE_URL", "http://127.0.0.1:8000").rstrip("/")
INVENTORY_SERVICE_URL = os.getenv("INVENTORY_SERVICE_URL", "http://127.0.0.1:8001").rstrip("/")
EXPECTED_BRANDS = {"SHEGLAM", "Huda Beauty", "Rare Beauty"}


@pytest.fixture(scope="module")
def http_client() -> httpx.Client:
    with httpx.Client(timeout=15.0) as client:
        yield client


def test_health_endpoints(http_client: httpx.Client) -> None:
    inv_response = http_client.get(f"{INVENTORY_SERVICE_URL}/health")
    ord_response = http_client.get(f"{ORDER_SERVICE_URL}/health")

    assert inv_response.status_code == 200
    assert ord_response.status_code == 200
    assert inv_response.json()["status"] == "ok"
    assert ord_response.json()["status"] == "ok"


def test_inventory_catalog_contains_expected_brands(http_client: httpx.Client) -> None:
    response = http_client.get(f"{INVENTORY_SERVICE_URL}/products")
    assert response.status_code == 200

    products = response.json()
    brands = {product["brand"] for product in products}
    assert EXPECTED_BRANDS.issubset(brands)


def test_scenario_1_successful_order_returns_200_and_updates_stock(
    http_client: httpx.Client,
) -> None:
    sku = "SHG-001"
    quantity = 2
    initial_stock = http_client.get(f"{INVENTORY_SERVICE_URL}/products/{sku}").json()["stock"]

    response = http_client.post(
        f"{ORDER_SERVICE_URL}/orders",
        json={
            "customer_name": "Valeria Gomez",
            "items": [{"sku": sku, "quantity": quantity}],
        },
    )
    assert response.status_code == 200

    order = response.json()
    assert order["order_id"].startswith("ORD-")
    assert order["status"] == "CONFIRMED"
    assert order["total_amount"] > 0

    after_order_stock = http_client.get(f"{INVENTORY_SERVICE_URL}/products/{sku}").json()["stock"]
    assert after_order_stock == initial_stock - quantity

    # Restore stock via cancellation so repeated test runs stay reproducible
    cancel_response = http_client.post(f"{ORDER_SERVICE_URL}/orders/{order['order_id']}/cancel")
    assert cancel_response.status_code == 200
    assert cancel_response.json()["status"] == "CANCELLED"

    restored_stock = http_client.get(f"{INVENTORY_SERVICE_URL}/products/{sku}").json()["stock"]
    assert restored_stock == initial_stock


def test_scenario_2_insufficient_inventory_returns_409(
    http_client: httpx.Client,
) -> None:
    sku = "RBT-002"
    initial_stock = http_client.get(f"{INVENTORY_SERVICE_URL}/products/{sku}").json()["stock"]

    response = http_client.post(
        f"{ORDER_SERVICE_URL}/orders",
        json={
            "customer_name": "Camila Ruiz",
            "items": [{"sku": sku, "quantity": initial_stock + 500}],
        },
    )
    assert response.status_code == 409
    assert "Insufficient stock" in response.json()["detail"]

    final_stock = http_client.get(f"{INVENTORY_SERVICE_URL}/products/{sku}").json()["stock"]
    assert final_stock == initial_stock


def test_scenario_3_simulated_internal_error_returns_500(
    http_client: httpx.Client,
) -> None:
    sku = "HDB-001"
    initial_stock = http_client.get(f"{INVENTORY_SERVICE_URL}/products/{sku}").json()["stock"]

    response = http_client.post(
        f"{ORDER_SERVICE_URL}/orders",
        json={
            "customer_name": "Sofia Perez",
            "items": [{"sku": sku, "quantity": 1}],
            "simulation": {"simulate_error": True},
        },
    )
    assert response.status_code == 500
    assert "Simulated internal error" in response.json()["detail"]

    final_stock = http_client.get(f"{INVENTORY_SERVICE_URL}/products/{sku}").json()["stock"]
    assert final_stock == initial_stock


def test_scenario_4_artificial_latency_3_seconds_returns_200(
    http_client: httpx.Client,
) -> None:
    sku = "RBT-001"
    start_time = time.perf_counter()
    response = http_client.post(
        f"{ORDER_SERVICE_URL}/orders",
        json={
            "customer_name": "Laura Diaz",
            "items": [{"sku": sku, "quantity": 1}],
            "simulation": {"simulate_latency": True},
        },
    )
    elapsed_seconds = time.perf_counter() - start_time

    assert response.status_code == 200
    assert elapsed_seconds >= 3.0

    order_id = response.json()["order_id"]
    cancel_response = http_client.post(f"{ORDER_SERVICE_URL}/orders/{order_id}/cancel")
    assert cancel_response.status_code == 200


def test_pydantic_validation_rejects_invalid_simulation_payload(
    http_client: httpx.Client,
) -> None:
    response = http_client.post(
        f"{ORDER_SERVICE_URL}/orders",
        json={
            "customer_name": "Invalid Payload",
            "items": [{"sku": "SHG-001", "quantity": 0}],
            "simulation": {"simulate_error": "invalid-boolean"},
        },
    )
    assert response.status_code == 422
