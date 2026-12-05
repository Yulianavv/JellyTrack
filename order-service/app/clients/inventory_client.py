from typing import Any

import httpx


class InventoryClientError(Exception):
    pass


class InventoryServiceUnavailableError(InventoryClientError):
    pass


class SimulatedInventoryServiceError(InventoryClientError):
    pass


class ProductNotFoundError(InventoryClientError):
    pass


class InsufficientStockError(InventoryClientError):
    pass


class InventoryClient:
    def __init__(self, base_url: str, timeout_seconds: float = 10.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds

    async def check_availability(
        self,
        items: list[dict[str, Any]],
        simulation: dict[str, Any],
    ) -> dict[str, Any]:
        url = f"{self._base_url}/products/availability"
        payload = {"items": items, "simulation": simulation}
        response = await self._request("POST", url, json=payload)

        if response.status_code == httpx.codes.NOT_FOUND:
            raise ProductNotFoundError(self._extract_detail(response))
        if response.status_code == httpx.codes.INTERNAL_SERVER_ERROR:
            raise SimulatedInventoryServiceError(self._extract_detail(response))
        if response.is_error:
            raise InventoryClientError(self._extract_detail(response))

        return response.json()

    async def get_product(self, sku: str) -> dict[str, Any]:
        url = f"{self._base_url}/products/{sku}"
        response = await self._request("GET", url)

        if response.status_code == httpx.codes.NOT_FOUND:
            raise ProductNotFoundError(self._extract_detail(response))
        if response.status_code == httpx.codes.INTERNAL_SERVER_ERROR:
            raise SimulatedInventoryServiceError(self._extract_detail(response))
        if response.is_error:
            raise InventoryClientError(self._extract_detail(response))

        return response.json()

    async def reserve_stock(self, sku: str, quantity: int) -> dict[str, Any]:
        url = f"{self._base_url}/products/{sku}/reserve"
        response = await self._request("POST", url, json={"quantity": quantity})

        if response.status_code == httpx.codes.NOT_FOUND:
            raise ProductNotFoundError(self._extract_detail(response))
        if response.status_code == httpx.codes.CONFLICT:
            raise InsufficientStockError(self._extract_detail(response))
        if response.status_code == httpx.codes.INTERNAL_SERVER_ERROR:
            raise SimulatedInventoryServiceError(self._extract_detail(response))
        if response.is_error:
            raise InventoryClientError(self._extract_detail(response))

        return response.json()

    async def release_stock(self, sku: str, quantity: int) -> dict[str, Any]:
        url = f"{self._base_url}/products/{sku}/release"
        response = await self._request("POST", url, json={"quantity": quantity})

        if response.status_code == httpx.codes.NOT_FOUND:
            raise ProductNotFoundError(self._extract_detail(response))
        if response.status_code == httpx.codes.INTERNAL_SERVER_ERROR:
            raise SimulatedInventoryServiceError(self._extract_detail(response))
        if response.is_error:
            raise InventoryClientError(self._extract_detail(response))

        return response.json()

    async def _request(
        self,
        method: str,
        url: str,
        json: dict[str, Any] | None = None,
    ) -> httpx.Response:
        try:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                return await client.request(method=method, url=url, json=json)
        except httpx.RequestError as exc:
            raise InventoryServiceUnavailableError(
                f"Unable to reach inventory-service at {self._base_url}."
            ) from exc

    @staticmethod
    def _extract_detail(response: httpx.Response) -> str:
        try:
            payload = response.json()
            if isinstance(payload, dict) and "detail" in payload:
                return str(payload["detail"])
        except ValueError:
            pass
        return f"Inventory service returned HTTP {response.status_code}."
