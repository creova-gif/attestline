from pydantic import BaseModel


class CartItem(BaseModel):
    sku: str
    qty: int
