from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = Field(..., examples=["ok"])
    service: str = Field(..., examples=["order-service"])
    version: str = Field(..., examples=["0.2.0"])


class OrderStatus(StrEnum):
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


class SimulationOptions(BaseModel):
    simulate_error: bool = Field(
        default=False,
        description="Simulate an HTTP 500 internal error during inventory verification.",
    )
    simulate_latency: bool = Field(
        default=False,
        description="Simulate a 3-second artificial latency during inventory verification.",
    )


class OrderItemRequest(BaseModel):
    sku: str = Field(..., min_length=1, examples=["SHG-001"])
    quantity: int = Field(..., gt=0, examples=[2])


class OrderCreateRequest(BaseModel):
    customer_name: str = Field(..., min_length=1, examples=["Valeria Gomez"])
    items: list[OrderItemRequest] = Field(..., min_length=1)
    simulation: SimulationOptions = Field(
        default_factory=SimulationOptions,
        description="Controlled fault and latency simulation flags.",
    )


class OrderItemResponse(BaseModel):
    sku: str
    product_name: str
    brand: str
    unit_price: float = Field(..., gt=0)
    quantity: int = Field(..., gt=0)
    subtotal: float = Field(..., gt=0)


class OrderResponse(BaseModel):
    order_id: str
    customer_name: str
    status: OrderStatus
    items: list[OrderItemResponse]
    total_amount: float = Field(..., gt=0)
    created_at: datetime
