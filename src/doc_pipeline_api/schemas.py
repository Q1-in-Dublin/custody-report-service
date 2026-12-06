from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class HoldingOut(BaseModel):
    custodian: str
    custodian_id: int
    isin: str
    valuation_date: date
    quantity: Decimal
    price: Decimal
    currency: str
