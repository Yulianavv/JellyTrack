import argparse
from dataclasses import dataclass
import sys
import time
from typing import Any

import httpx


@dataclass(frozen=True)
class TrafficScenario:
    name: str
    payload: dict[str, Any]
    expected_status: int
    min_duration_seconds: float = 0.0


SCENARIOS: list[TrafficScenario] = [
    TrafficScenario(
        name="1. Successful Order",
        payload={
            "customer_name": "Valeria Gomez",
            "items": [
                {"sku": "SHG-001", "quantity": 1},
                {"sku": "HDB-002", "quantity": 1},
            ],
        },
        expected_status=200,
    ),
    TrafficScenario(
        name="2. Insufficient Inventory",
        payload={
            "customer_name": "Camila Ruiz",
            "items": [{"sku": "RBT-002", "quantity": 999}],
        },
        expected_status=409,
    ),
    TrafficScenario(
        name="3. Simulated Internal Error",
        payload={
            "customer_name": "Sofia Perez",
            "items": [{"sku": "HDB-001", "quantity": 1}],
            "simulation": {"simulate_error": True},
        },
        expected_status=500,
    ),
    TrafficScenario(
        name="4. Artificial Latency (3s)",
        payload={
            "customer_name": "Laura Diaz",
            "items": [{"sku": "RBT-001", "quantity": 1}],
            "simulation": {"simulate_latency": True},
        },
        expected_status=200,
        min_duration_seconds=3.0,
    ),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate reproducible traffic across all four JellyTrack scenarios."
    )
    parser.add_argument(
        "--order-url",
        default="http://127.0.0.1:8000",
        help="Base URL of order-service (default: http://127.0.0.1:8000).",
    )
    parser.add_argument(
        "--rounds",
        type=int,
        default=3,
        help="Number of full scenario rounds to execute (default: 3).",
    )
    parser.add_argument(
        "--keep-stock-reserved",
        action="store_true",
        help="Do not cancel confirmed orders after each round (stock will decrease).",
    )
    return parser.parse_args()


def run_traffic(order_url: str, rounds: int, release_stock: bool) -> int:
    base_url = order_url.rstrip("/")
    total_tests = 0
    passed_tests = 0
    failed_tests = 0

    header = (
        f"{'Round':<7} | {'Scenario':<28} | {'Expected':<8} | "
        f"{'Actual':<8} | {'Duration (ms)':<13} | {'Result':<6}"
    )
    separator = "-" * len(header)
    print(header)
    print(separator)

    with httpx.Client(timeout=15.0) as client:
        for round_number in range(1, rounds + 1):
            for scenario in SCENARIOS:
                total_tests += 1
                start_time = time.perf_counter()
                actual_status: int | str = "ERR"
                order_id: str | None = None

                try:
                    response = client.post(
                        f"{base_url}/orders",
                        json=scenario.payload,
                    )
                    actual_status = response.status_code
                    if response.status_code == 200:
                        order_id = response.json().get("order_id")
                except httpx.HTTPError:
                    actual_status = "ERR"

                elapsed_seconds = time.perf_counter() - start_time
                duration_ms = elapsed_seconds * 1000

                status_matches = actual_status == scenario.expected_status
                latency_matches = elapsed_seconds >= scenario.min_duration_seconds
                is_pass = status_matches and latency_matches

                if is_pass:
                    passed_tests += 1
                    result_label = "PASS"
                else:
                    failed_tests += 1
                    result_label = "FAIL"

                print(
                    f"{round_number:<7} | {scenario.name:<28} | "
                    f"{scenario.expected_status:<8} | {str(actual_status):<8} | "
                    f"{duration_ms:<13.2f} | {result_label:<6}"
                )

                # Release stock so repeated traffic rounds remain reproducible
                if release_stock and order_id is not None:
                    try:
                        client.post(f"{base_url}/orders/{order_id}/cancel")
                    except httpx.HTTPError:
                        pass

    print(separator)
    print(
        f"Summary: total={total_tests}, passed={passed_tests}, failed={failed_tests}"
    )
    return 0 if failed_tests == 0 else 1


def main() -> None:
    args = parse_args()
    if args.rounds < 1:
        print("Error: --rounds must be >= 1.", file=sys.stderr)
        sys.exit(2)
    exit_code = run_traffic(
        order_url=args.order_url,
        rounds=args.rounds,
        release_stock=not args.keep_stock_reserved,
    )
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
