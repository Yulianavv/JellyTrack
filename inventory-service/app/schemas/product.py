from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = Field(..., examples=["ok"])
    service: str = Field(..., examples=["inventory-service"])
    version: str = Field(..., examples=["0.2.0"])


class SimulationOptions(BaseModel):
    simulate_error: bool = Field(
        default=False,
        description="Trigger a controlled HTTP 500 internal server error.",
    )
    simulate_latency: bool = Field(
        default=False,
        description="Apply an artificial 3-second latency before responding.",
    )


class ProductResponse(BaseModel):
    sku: str
    name: str
    brand: str
    category: str
    shade: str
    price: float = Field(..., gt=0)
    stock: int = Field(..., ge=0)


class AvailabilityItemRequest(BaseModel):
    sku: str = Field(..., min_length=1)
    quantity: int = Field(..., gt=0)


class AvailabilityCheckRequest(BaseModel):
    items: list[AvailabilityItemRequest] = Field(..., min_length=1)
    simulation: SimulationOptions = Field(default_factory=SimulationOptions)


class AvailabilityItemResponse(BaseModel):
    sku: str
    product_name: str
    brand: str
    unit_price: float = Field(..., gt=0)
    requested_quantity: int = Field(..., gt=0)
    available_stock: int = Field(..., ge=0)
    is_available: bool


class AvailabilityCheckResponse(BaseModel):
    all_available: bool
    items: list[AvailabilityItemResponse]


class StockAdjustmentRequest(BaseModel):
    quantity: int = Field(..., gt=0)


class StockReservationResponse(BaseModel):
    sku: str
    reserved_quantity: int
    remaining_stock: int


class StockReleaseResponse(BaseModel):
    sku: str
    released_quantity: int
    current_stock: int
