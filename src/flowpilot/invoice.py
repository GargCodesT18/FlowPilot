"""USD amounts cross JSON boundaries as plain decimal strings."""

from decimal import ROUND_HALF_UP, Context, Decimal, localcontext
from typing import Literal
from unicodedata import category

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Invoice(BaseModel):
    model_config = ConfigDict(
        strict=True, frozen=True, extra="forbid", hide_input_in_errors=True
    )

    customer_name: str = Field(min_length=1, max_length=100)
    currency: Literal["USD"]
    amount: str = Field(pattern=r"^(0|[1-9][0-9]{0,6})(\.[0-9]{1,2})?$", max_length=10)
    discount_percent: str = Field(
        pattern=r"^(0|[1-9][0-9]?)(\.[0-9]{1,6})?$", max_length=9
    )
    description: str | None = Field(default=None, max_length=250)

    @field_validator("customer_name", "description")
    @classmethod
    def visible_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.strip() or any(
            category(c)[0] == "C" or c in "\u2028\u2029" for c in value
        ):
            raise ValueError("Expected visible single-line text")
        return value.strip()

    @field_validator("amount")
    @classmethod
    def valid_amount(cls, value: str) -> str:
        if not 0 < Decimal(value) <= 1_000_000:
            raise ValueError("Amount outside USD limits")
        return value

    @property
    def total(self) -> Decimal:
        """Round once at the final cent, independently of caller precision."""
        with localcontext(Context(prec=28, rounding=ROUND_HALF_UP)):
            net = Decimal(self.amount) * (100 - Decimal(self.discount_percent)) / 100
            return net.quantize(Decimal("0.01"))
