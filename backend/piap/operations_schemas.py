from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Code = Annotated[str, Field(min_length=1, max_length=32, pattern=r"^[A-Z0-9][A-Z0-9._-]*$")]
BatchCode = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[A-Z0-9][A-Z0-9._-]*$")]
Name = Annotated[str, Field(min_length=1, max_length=100)]
Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
Units = Annotated[int, Field(gt=0, le=100_000_000)]


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class MedicineFields(Input):
    name: Name
    generic_name: Name
    brand: Name
    category: Annotated[str, Field(min_length=1, max_length=80)]
    manufacturer: Name
    purchase_price: Money
    selling_price: Money
    reorder_level: Annotated[int, Field(ge=0, le=100_000_000)]


class MedicineCreate(MedicineFields):
    sku: Code


class SupplierFields(Input):
    name: Name
    contact_name: Name
    email: Annotated[str, Field(max_length=150, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")]
    phone: Annotated[str, Field(min_length=1, max_length=40)]
    address: Annotated[str, Field(min_length=1, max_length=200)]


class SupplierCreate(SupplierFields):
    code: Code


class SupplierLink(Input):
    sku: Code


class BatchCreate(Input):
    batch_number: BatchCode
    sku: Code
    manufactured_on: date
    expires_on: date

    @model_validator(mode="after")
    def date_order(self):
        if self.manufactured_on >= self.expires_on:
            raise ValueError("Manufacture date must precede expiry")
        return self


class Receipt(Input):
    batch_number: BatchCode
    supplier_code: Code
    quantity: Units
    unit_price: Money
    expected_on: date | None = None


class Issue(Input):
    sku: Code
    quantity: Units
    kind: Literal["sale", "disposal"] = "sale"
    batch_number: BatchCode | None = None

    @model_validator(mode="after")
    def allocation(self):
        if (self.kind == "disposal") != (self.batch_number is not None):
            raise ValueError("Provide a batch number only for disposal")
        return self
