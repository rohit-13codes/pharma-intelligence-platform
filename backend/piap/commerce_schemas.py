from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_serializer

from piap.operations_schemas import BatchCode, Code, Input, Money, Units

Rate = Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)]


class SaleItem(Input):
    sku: Code
    quantity: Units
    unit_price: Money


class NewInvoice(Input):
    items: Annotated[list[SaleItem], Field(min_length=1, max_length=100)]
    discount_rate: Rate = Decimal(0)
    tax_rate: Rate = Decimal(0)


class Reversal(Input):
    reason: Annotated[str, Field(min_length=1, max_length=250)]
    condition: Literal["sealed", "opened", "damaged", "unknown"] = "unknown"


class PurchaseItem(Input):
    sku: Code
    quantity: Units
    unit_cost: Money


class NewPurchase(Input):
    supplier_code: Code
    expected_on: date
    items: Annotated[list[PurchaseItem], Field(min_length=1, max_length=100)]


class StatusChange(Input):
    status: Literal["Pending", "Approved", "Rejected", "Ordered", "Cancelled"]
    reason: Annotated[str, Field(min_length=1, max_length=250)] | None = None


class ReceiptItem(Input):
    batch_number: BatchCode
    quantity: Units


class NewGoodsReceipt(Input):
    receipt_key: Code
    items: Annotated[list[ReceiptItem], Field(min_length=1, max_length=100)]


class ReturnItem(Input):
    reference: Annotated[str, Field(min_length=1, max_length=50)]
    quantity: Units


class NewReturn(Reversal):
    return_key: Code
    items: Annotated[list[ReturnItem], Field(min_length=1, max_length=100)]


class LeadTime(Input):
    days: Annotated[int, Field(ge=1, le=365)]


class InvoiceTotals(BaseModel):
    subtotal: Decimal
    discount: Decimal
    net: Decimal
    tax: Decimal
    total: Decimal


class AllocationDetail(BaseModel):
    reference: str
    sku: str
    batch_number: str
    quantity: int
    returned: int
    unit_price: Decimal
    net: Decimal
    tax: Decimal
    unit_cost: Decimal | None


class ReturnSummary(BaseModel):
    return_key: str
    returned_on: date
    reason: str


class AuditedEvent(BaseModel):
    occurred_at: datetime

    @field_serializer("occurred_at")
    def timestamp_utc(self, value: datetime) -> str:
        return value.astimezone(timezone.utc).isoformat()


class ReversalSummary(AuditedEvent):
    invoice_number: str
    returned_on: date
    reason: str


class InvoiceDetail(InvoiceTotals):
    number: str
    sold_on: date
    discount_rate: Decimal
    tax_rate: Decimal
    cogs: Decimal | None
    items: list[AllocationDetail]
    reversal: ReversalSummary | None
    returns: list[ReturnSummary]


class PurchaseLineDetail(BaseModel):
    sku: str
    quantity: int
    received: int
    unit_cost: Decimal


class PurchaseEventDetail(AuditedEvent):
    id: int
    status: str


class ReceiptSummary(BaseModel):
    receipt_key: str
    received_on: date


class PurchaseDetail(BaseModel):
    number: str
    supplier_code: str
    status: str
    created_on: date
    expected_on: date
    ordered_on: date | None = None
    items: list[PurchaseLineDetail]
    events: list[PurchaseEventDetail]
    receipts: list[ReceiptSummary]
    total: Decimal
    approval_mode: Literal["Authenticated"]
    decision: dict | None = None
