from app.models import Order
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1")


@router.get("/orders/{order_id}", response_model=Order)
async def get_order(order_id: str) -> Order:
    return Order(order_id=order_id, total=0.0, currency="usd")
