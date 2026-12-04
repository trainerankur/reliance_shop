from typing import Literal

from pydantic import BaseModel, Field, StrictInt, StrictStr


class Product(BaseModel):
    id: int
    name: str
    category: str
    price: float = Field(gt=0)
    stock_quantity: int = Field(ge=0)
    active: bool = True


class StockQuantityUpdate(BaseModel):
    stock_quantity: StrictInt = Field(ge=0)


class LoginRequest(BaseModel):
    username: StrictStr = Field(min_length=1, max_length=256)
    password: StrictStr = Field(min_length=1, max_length=1024)


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"]
    expires_in: int
