from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
from typing import Literal
from uuid import uuid4
from datetime import date

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import case, func, select

from piap.commerce_models import (
    GoodsReceipt, GoodsReceiptMovement, Invoice, InvoiceAllocation, InvoiceReturn, InvoiceReturnLine, InvoiceReversal,
    PurchaseEvent, PurchaseLine, PurchaseOrder, SupplierLeadTime,
)
from piap.commerce_schemas import (
    InvoiceDetail, InvoiceTotals, LeadTime, NewGoodsReceipt, NewInvoice, NewPurchase,
    NewReturn, PurchaseDetail, Reversal, StatusChange,
)
from piap.cost_layers import attribute, consume
from piap.integrity_models import OrderCreator, PurchaseDecision, Quarantine
from piap.security import audit, demand
from piap.operations import Database, Page, encode, paginate, require, search, today
from piap.operations_models import Batch, Medicine, SaleRecord, StockMovement, Supplier, SupplierMedicine

router = APIRouter(prefix="/api/commerce", tags=["Commerce"])
ZERO = Decimal("0.00")
TRANSITIONS = {
    "Draft": {"Pending", "Cancelled"},
    "Pending": {"Approved", "Rejected", "Cancelled"},
    "Approved": {"Ordered", "Cancelled"},
    "Ordered": {"Cancelled"},
}


def money(amount):
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def amounts(gross, discount_rate, tax_rate):
    net = gross - money(gross * discount_rate / 100)
    return net, money(net * tax_rate / 100)


def invoice_details(session, invoice):
    allocation = InvoiceAllocation
    stmt = (
        select(SaleRecord.reference, SaleRecord.sku, SaleRecord.quantity, SaleRecord.unit_price,
               StockMovement.batch_number, allocation.net, allocation.tax, allocation.unit_cost)
        .join(allocation, allocation.reference == SaleRecord.reference)
        .join(StockMovement, StockMovement.id == SaleRecord.movement_id)
        .where(allocation.invoice_number == invoice.number)
        .order_by(StockMovement.id)
    )
    rows = session.execute(stmt).mappings().all()
    returned = dict(session.execute(
        select(InvoiceReturnLine.reference, func.sum(InvoiceReturnLine.quantity))
        .join(InvoiceReturn, InvoiceReturn.id == InvoiceReturnLine.return_id)
        .where(InvoiceReturn.invoice_number == invoice.number)
        .group_by(InvoiceReturnLine.reference)
    ).all())
    returns = session.scalars(select(InvoiceReturn).where(InvoiceReturn.invoice_number == invoice.number)
                              .order_by(InvoiceReturn.id)).all()
    subtotal = sum((row.quantity * row.unit_price for row in rows), ZERO)
    net = sum((row.net for row in rows), ZERO)
    tax = sum((row.tax for row in rows), ZERO)
    cogs = (sum((row.quantity * row.unit_cost for row in rows), ZERO)
            if all(row.unit_cost is not None for row in rows) else None)
    return {**encode(invoice), "items": encode([{**row, "returned": returned.get(row.reference, 0)} for row in rows]), "subtotal": str(subtotal),
            "discount": str(subtotal - net), "net": str(net), "tax": str(tax), "total": str(net + tax), "cogs": encode(cogs),
            "reversal": encode(session.get(InvoiceReversal, invoice.number)),
            "returns": encode([{"return_key": entry.return_key, "reason": entry.reason,
                                "returned_on": entry.returned_on} for entry in returns])}


@router.post("/invoices/preview", response_model=InvoiceTotals)
def quote_invoice(body: NewInvoice):
    subtotal = sum((line.quantity * line.unit_price for line in body.items), ZERO)
    net, tax = amounts(subtotal, body.discount_rate, body.tax_rate)
    return encode({"subtotal": subtotal, "discount": subtotal - net, "net": net,
                   "tax": tax, "total": net + tax})


@router.post("/invoices", status_code=201, response_model=InvoiceDetail)
def create_invoice(body: NewInvoice, session: Database, request: Request):
    with session.begin():
        items = {sku: require(session, Medicine, sku, "Medicine", lock=True)
                 for sku in sorted({line.sku for line in body.items})}
        if any(not item.active for item in items.values()):
            raise HTTPException(409, "All medicines must be active")
        invoice = Invoice(number=f"INV-{uuid4().hex.upper()}", sold_on=today(),
                          discount_rate=body.discount_rate, tax_rate=body.tax_rate)
        session.add(invoice)
        session.flush()
        gross = prior_net = prior_tax = ZERO
        for line in body.items:
            stmt = select(Batch).where(Batch.sku == line.sku, Batch.quantity > 0,
                                       Batch.expires_on >= invoice.sold_on,
                                       Batch.manufactured_on <= invoice.sold_on)
            stock = session.scalars(stmt.order_by(Batch.expires_on, Batch.batch_number)).all()
            if sum(batch.quantity for batch in stock) < line.quantity:
                raise HTTPException(409, f"Insufficient eligible stock for {line.sku}")
            remaining = line.quantity
            for batch in stock:
                quantity = min(remaining, batch.quantity)
                for layer, units in consume(session, batch, quantity):
                    movement = StockMovement(sku=line.sku, batch_number=batch.batch_number,
                                             kind="sale", quantity=units, unit_price=line.unit_price)
                    session.add(movement)
                    session.flush()
                    attribute(session, movement, layer)
                    reference = f"POS-{movement.id}"
                    session.add(SaleRecord(reference=reference, sku=line.sku, sold_on=invoice.sold_on,
                                           quantity=units, unit_price=line.unit_price, movement_id=movement.id))
                    session.flush()
                    gross += units * line.unit_price
                    net, tax = amounts(gross, body.discount_rate, body.tax_rate)
                    session.add(InvoiceAllocation(reference=reference, invoice_number=invoice.number,
                                                  net=net - prior_net, tax=tax - prior_tax, unit_cost=layer.unit_cost))
                    prior_net, prior_tax = net, tax
                remaining -= quantity
                if not remaining:
                    break
        audit(session, request, "create_invoice", "invoice", invoice.number,
              after={"net": str(prior_net), "tax": str(prior_tax)})
        request.state.detailed_audit = True
        return InvoiceDetail.model_validate(invoice_details(session, invoice))


@router.get("/invoices")
def invoices(session: Database, paging: Page, start: date | None = None, end: date | None = None):
    totals = (
        select(InvoiceAllocation.invoice_number,
               func.sum(InvoiceAllocation.net + InvoiceAllocation.tax).label("total"))
        .group_by(InvoiceAllocation.invoice_number).subquery()
    )
    returns = select(InvoiceReturn.invoice_number).distinct().subquery()
    status = case((InvoiceReversal.invoice_number.is_not(None), "Reversed"),
                  (returns.c.invoice_number.is_not(None), "Return recorded"), else_="Posted")
    stmt = search(
        select(Invoice.number, Invoice.sold_on, status.label("status"), totals.c.total)
        .join(totals, totals.c.invoice_number == Invoice.number)
        .outerjoin(InvoiceReversal, InvoiceReversal.invoice_number == Invoice.number)
        .outerjoin(returns, returns.c.invoice_number == Invoice.number),
        paging.q, Invoice.number,
    )
    if start:
        stmt = stmt.where(Invoice.sold_on >= start)
    if end:
        stmt = stmt.where(Invoice.sold_on <= end)
    return paginate(session, stmt.order_by(Invoice.sold_on.desc(), Invoice.number), paging, mappings=True)


@router.get("/invoices/{number}", response_model=InvoiceDetail)
def fetch_invoice(number: str, session: Database):
    return invoice_details(session, require(session, Invoice, number, "Invoice"))


@router.post("/invoices/{number}/reverse", response_model=InvoiceDetail)
def reverse_invoice(number: str, body: Reversal, session: Database, request: Request):
    with session.begin():
        invoice = require(session, Invoice, number, "Invoice", lock=True)
        if session.get(InvoiceReversal, number):
            raise HTTPException(409, "Invoice already reversed")
        detail = invoice_details(session, invoice)
        if detail["returns"]:
            raise HTTPException(409, "This invoice has returns. Submit a return for remaining units.")
        for sku in sorted({row["sku"] for row in detail["items"]}):
            require(session, Medicine, sku, "Medicine", lock=True)
        for row in detail["items"]:
            movement = quarantine_stock(session, request, number, row, row["quantity"], body)
            session.get(InvoiceAllocation, row["reference"]).return_movement_id = movement.id
        session.add(InvoiceReversal(invoice_number=number, returned_on=today(), reason=body.reason))
        session.flush()
        audit(session, request, "reverse_invoice", "invoice", number,
              before={"status": "Posted"}, after={"status": "Reversed"})
        request.state.detailed_audit = True
        return InvoiceDetail.model_validate(invoice_details(session, invoice))


def quarantine_stock(session, request, invoice_number, row, quantity, body):
    batch = require(session, Batch, row["batch_number"], "Batch")
    sale = require(session, SaleRecord, row["reference"], "Sale allocation")
    movement = StockMovement(batch_number=batch.batch_number, sku=batch.sku, kind="return",
                             quantity=quantity, unit_price=row["unit_price"])
    session.add(movement)
    session.flush()
    session.add(Quarantine(movement_id=movement.id, sale_movement_id=sale.movement_id,
                           batch_number=batch.batch_number, invoice_number=invoice_number,
                           actor_id=request.state.principal.user_id, quantity=quantity,
                           unit_cost=row["unit_cost"], reason=body.reason, condition=body.condition,
                           status="Pending"))
    return movement


@router.post("/invoices/{number}/returns", status_code=201, response_model=InvoiceDetail)
def return_items(number: str, body: NewReturn, session: Database, request: Request):
    with session.begin():
        invoice = require(session, Invoice, number, "Invoice", lock=True)
        requested = {item.reference: item.quantity for item in body.items}
        if len(requested) != len(body.items):
            raise HTTPException(422, "Each allocation may appear once per return")
        digest = sha256(repr((body.reason, body.condition, sorted(requested.items()))).encode()).hexdigest()
        prior = session.scalar(select(InvoiceReturn).where(
            InvoiceReturn.invoice_number == number, InvoiceReturn.return_key == body.return_key))
        if prior:
            if prior.payload_hash != digest:
                raise HTTPException(409, "Return key is already used with different content")
            return InvoiceDetail.model_validate(invoice_details(session, invoice))
        detail = invoice_details(session, invoice)
        if detail["reversal"]:
            raise HTTPException(409, "This invoice was reversed")
        rows = {row["reference"]: row for row in detail["items"]}
        if requested.keys() - rows.keys():
            raise HTTPException(422, "All return items must belong to this invoice")
        for sku in sorted({rows[reference]["sku"] for reference in requested}):
            require(session, Medicine, sku, "Medicine", lock=True)
        returned = InvoiceReturn(invoice_number=number, return_key=body.return_key, payload_hash=digest,
                                 reason=body.reason, returned_on=today())
        session.add(returned)
        session.flush()
        for reference, quantity in requested.items():
            row = rows[reference]
            before = row["returned"]
            after = before + quantity
            if after > row["quantity"]:
                raise HTTPException(409, f"Return exceeds issued units for {reference}")
            movement = quarantine_stock(session, request, number, row, quantity, body)
            net, tax = [money(Decimal(row[column]) * after / row["quantity"])
                        - money(Decimal(row[column]) * before / row["quantity"])
                        for column in ("net", "tax")]
            session.add(InvoiceReturnLine(return_id=returned.id, reference=reference, movement_id=movement.id,
                                          quantity=quantity, net=net, tax=tax))
        audit(session, request, "return_items", "invoice", number,
              before={"units_returned": sum(row["returned"] for row in rows.values())},
              after={"units_quarantined": sum(requested.values()), "reference": body.return_key})
        request.state.detailed_audit = True
        return InvoiceDetail.model_validate(invoice_details(session, invoice))


@router.get("/sales-history")
def sales_history(session: Database, paging: Page, start: date | None = None, end: date | None = None):
    stmt = search(
        select(SaleRecord.reference, SaleRecord.sku, SaleRecord.sold_on, SaleRecord.quantity,
               SaleRecord.unit_price, InvoiceAllocation.invoice_number)
        .outerjoin(InvoiceAllocation, InvoiceAllocation.reference == SaleRecord.reference),
        paging.q, SaleRecord.reference, SaleRecord.sku, InvoiceAllocation.invoice_number,
    )
    if start:
        stmt = stmt.where(SaleRecord.sold_on >= start)
    if end:
        stmt = stmt.where(SaleRecord.sold_on <= end)
    return paginate(session, stmt.order_by(SaleRecord.sold_on.desc(), SaleRecord.reference), paging, mappings=True)


def purchase_details(session, order):
    lines = session.scalars(select(PurchaseLine).where(PurchaseLine.order_number == order.number)
                            .order_by(PurchaseLine.sku)).all()
    events = session.scalars(select(PurchaseEvent).where(PurchaseEvent.order_number == order.number)
                             .order_by(PurchaseEvent.id)).all()
    receipts = session.scalars(select(GoodsReceipt).where(GoodsReceipt.order_number == order.number)
                               .order_by(GoodsReceipt.received_on, GoodsReceipt.receipt_key)).all()
    decision = session.get(PurchaseDecision, order.number)
    return PurchaseDetail.model_validate({**encode(order), "items": encode(lines), "events": encode(events),
            "receipts": [{"receipt_key": receipt.receipt_key, "received_on": receipt.received_on}
                         for receipt in receipts],
            "total": str(sum((line.quantity * line.unit_cost for line in lines), ZERO)),
            "approval_mode": "Authenticated", "decision": encode(decision)})


@router.post("/purchase-orders", status_code=201, response_model=PurchaseDetail)
def create_purchase(body: NewPurchase, session: Database, request: Request):
    with session.begin():
        current = today()
        if body.expected_on < current:
            raise HTTPException(422, "Expected delivery cannot be before today")
        if len({line.sku for line in body.items}) != len(body.items):
            raise HTTPException(422, "Each SKU may appear once per purchase order")
        require(session, Supplier, body.supplier_code, "Supplier")
        order = PurchaseOrder(number=f"PO-{uuid4().hex.upper()}", supplier_code=body.supplier_code,
                              status="Draft", created_on=current, expected_on=body.expected_on)
        session.add(order)
        session.flush()
        for line in body.items:
            medicine = require(session, Medicine, line.sku, "Medicine")
            if not medicine.active or session.get(SupplierMedicine, (body.supplier_code, line.sku)) is None:
                raise HTTPException(409, f"{line.sku} must be active and linked to the supplier")
            session.add(PurchaseLine(order_number=order.number, received=0, **line.model_dump()))
        session.add(PurchaseEvent(order_number=order.number, status=order.status))
        session.add(OrderCreator(order_number=order.number, actor_id=request.state.principal.user_id))
        audit(session, request, "create_purchase", "purchase_order", order.number, after={"status": "Draft"})
        request.state.detailed_audit = True
        return purchase_details(session, order)


@router.get("/purchase-orders")
def purchases(session: Database, paging: Page, status: str = "", start: date | None = None, end: date | None = None):
    stmt = search(select(PurchaseOrder), paging.q, PurchaseOrder.number, PurchaseOrder.supplier_code)
    if status:
        stmt = stmt.where(PurchaseOrder.status == status)
    if start:
        stmt = stmt.where(PurchaseOrder.created_on >= start)
    if end:
        stmt = stmt.where(PurchaseOrder.created_on <= end)
    return paginate(session, stmt.order_by(PurchaseOrder.created_on.desc(), PurchaseOrder.number), paging)


@router.get("/purchase-orders/{number}", response_model=PurchaseDetail)
def fetch_purchase(number: str, session: Database):
    return purchase_details(session, require(session, PurchaseOrder, number, "Purchase order"))


@router.post("/purchase-orders/{number}/status", response_model=PurchaseDetail)
def change_status(number: str, body: StatusChange, session: Database, request: Request):
    reviewing = body.status in {"Approved", "Rejected"}
    actor = request.state.principal
    demand(actor, "purchase.approve" if reviewing else "purchase.create")
    if body.status == "Rejected" and not body.reason:
        raise HTTPException(422, "Enter a rejection reason")
    with session.begin():
        order = require(session, PurchaseOrder, number, "Purchase order", lock=True)
        if body.status not in TRANSITIONS.get(order.status, set()):
            raise HTTPException(409, f"Cannot move from {order.status} to {body.status}")
        previous = order.status
        if reviewing:
            creator = session.get(OrderCreator, number)
            if creator and creator.actor_id == actor.user_id:
                raise HTTPException(403, "An independent reviewer must decide this order")
            session.add(PurchaseDecision(order_number=number, actor_id=actor.user_id,
                                         outcome=body.status, reason=body.reason))
        order.status = body.status
        if body.status == "Ordered":
            order.ordered_on = today()
        session.add(PurchaseEvent(order_number=number, status=order.status))
        audit(session, request, "change_status", "purchase_order", number,
              before={"status": previous}, after={"status": order.status})
        request.state.detailed_audit = True
        return purchase_details(session, order)


@router.post("/purchase-orders/{number}/receipts", status_code=201, response_model=PurchaseDetail)
def receive_purchase(number: str, body: NewGoodsReceipt, session: Database, request: Request):
    with session.begin():
        order = require(session, PurchaseOrder, number, "Purchase order", lock=True)
        items = {item.batch_number: item for item in body.items}
        if len(items) != len(body.items):
            raise HTTPException(422, "Each batch may appear once per receipt")
        payload = repr(sorted((key, item.quantity) for key, item in items.items()))
        digest = sha256(payload.encode()).hexdigest()
        existing = session.get(GoodsReceipt, (number, body.receipt_key))
        if existing:
            if existing.payload_hash != digest:
                raise HTTPException(409, "Receipt key is already used with different items")
            return purchase_details(session, order)
        if order.status not in {"Ordered", "Partially Received"}:
            raise HTTPException(409, "Order is not open for receipts")
        batches = [require(session, Batch, key, "Batch") for key in items]
        lines = {line.sku: line for line in session.scalars(
            select(PurchaseLine).where(PurchaseLine.order_number == number))}
        medicines = {sku: require(session, Medicine, sku, "Medicine", lock=True)
                     for sku in sorted({batch.sku for batch in batches})}
        current = today()
        session.add(GoodsReceipt(order_number=number, receipt_key=body.receipt_key,
                                 received_on=current, payload_hash=digest))
        session.flush()
        for batch in batches:
            session.refresh(batch)
            line = lines.get(batch.sku)
            quantity = items[batch.batch_number].quantity
            if line is None or line.received + quantity > line.quantity:
                raise HTTPException(409, f"Receipt exceeds remaining order quantity for {batch.sku}")
            if not medicines[batch.sku].active or not batch.manufactured_on <= current <= batch.expires_on:
                raise HTTPException(409, "Receipts require an active medicine and an eligible batch")
            if batch.quantity + quantity > 2_147_483_647:
                raise HTTPException(409, "Batch quantity would exceed its storage limit")
            line.received += quantity
            batch.quantity += quantity
            movement = StockMovement(batch_number=batch.batch_number, sku=batch.sku, kind="receipt",
                                     supplier_code=order.supplier_code, quantity=quantity,
                                     unit_price=line.unit_cost, expected_on=order.expected_on)
            session.add(movement)
            session.flush()
            session.add(GoodsReceiptMovement(movement_id=movement.id, order_number=number,
                                             receipt_key=body.receipt_key))
        previous_status = order.status
        status = "Received" if all(line.received == line.quantity for line in lines.values()) else "Partially Received"
        if order.status != status:
            order.status = status
            session.add(PurchaseEvent(order_number=number, status=status))
        return purchase_details(session, order)








@router.put("/suppliers/{code}/lead-time")
def set_lead_time(code: str, body: LeadTime, session: Database):
    with session.begin():
        require(session, Supplier, code, "Supplier", lock=True)
        entry = session.get(SupplierLeadTime, code)
        if entry:
            entry.days = body.days
        else:
            session.add(SupplierLeadTime(supplier_code=code, days=body.days))
        return {"supplier_code": code, "days": body.days}
