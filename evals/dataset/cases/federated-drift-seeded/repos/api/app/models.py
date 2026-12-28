from pydantic import BaseModel


class Order(BaseModel):
    order_id: str
    total: float
    currency: str
