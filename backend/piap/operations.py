from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from sqlalchemy import Date, case, cast, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from piap.db import SessionLocal
from piap.security import audit, demand
from piap.cost_layers import attribute, consume
from piap.integrity_models import Quarantine
from piap.operations_models import Batch, Medicine, SaleRecord, StockMovement, Supplier, SupplierMedicine
from piap.operations_schemas import BatchCreate, Issue, MedicineCreate, MedicineFields, Receipt, SupplierCreate, SupplierFields, SupplierLink

router = APIRouter(prefix="/api", tags=["Operations"])


def db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


Database = Annotated[Session, Depends(db)]


class Paging:
    def __init__(
        self, q: Annotated[str, Query(max_length=100)] = "",
        page: Annotated[int, Query(ge=1, le=100_000)] = 1,
        size: Annotated[int, Query(ge=1, le=100)] = 20,
    ):
        self.q = q.strip()
        self.page = page
        self.size = size


Page = Annotated[Paging, Depends(Paging)]


def today() -> date:
    return datetime.now(timezone.utc).date()


def encode(value):
    return jsonable_encoder(value, custom_encoder={Decimal: str})


def search(statement, q, *columns):
    if q:
        return statement.where(or_(*(column.icontains(q, autoescape=True) for column in columns)))
    return statement


def paginate(session, statement, paging, *, mappings=False):
    total = session.scalar(select(func.count()).select_from(statement.order_by(None).subquery()))
    rows = session.execute(statement.offset((paging.page - 1) * paging.size).limit(paging.size))
    return {
        "items": encode([dict(row) for row in rows.mappings()] if mappings else rows.scalars().all()),
        "total": total, "page": paging.page, "size": paging.size,
    }


def require(session, model, key, label, *, lock=False):
    entity = session.get(model, key, with_for_update=lock)
    if entity is None:
        raise HTTPException(404, f"{label} was not found")
    return entity


def create(session, entity, duplicate_message):
    try:
        with session.begin():
            session.add(entity)
            session.flush()
            result = encode(entity)
    except IntegrityError as error:
        raise HTTPException(409, duplicate_message) from error
    return result


@router.get("/medicines")
def medicines(session: Database, paging: Page, category: str = "", status: Literal["all", "active", "inactive"] = "all"):
    stmt = search(select(Medicine), paging.q, Medicine.sku, Medicine.name, Medicine.generic_name,
                  Medicine.brand, Medicine.manufacturer)
    if category:
        stmt = stmt.where(Medicine.category == category)
    if status != "all":
        stmt = stmt.where(Medicine.active == (status == "active"))
    result = paginate(session, stmt.order_by(Medicine.name, Medicine.sku), paging)
    result["categories"] = session.scalars(select(Medicine.category).distinct().order_by(Medicine.category)).all()
    return result


@router.post("/medicines", status_code=201)
def create_medicine(body: MedicineCreate, session: Database):
    return create(session, Medicine(**body.model_dump()), "That medicine SKU already exists")


@router.get("/medicines/{sku}")
def medicine(sku: str, session: Database):
    return encode(require(session, Medicine, sku, "Medicine"))


@router.put("/medicines/{sku}")
def edit_medicine(sku: str, body: MedicineFields, session: Database, request: Request):
    with session.begin():
        record = require(session, Medicine, sku, "Medicine", lock=True)
        values = body.model_dump()
        before = encode({name: getattr(record, name) for name in values})
        for name, value in values.items():
            setattr(record, name, value)
        audit(session, request, "edit_medicine", "medicine", sku, before=before, after=encode(values))
        request.state.detailed_audit = True
        return encode(record)


@router.post("/medicines/{sku}/deactivate")
def deactivate_medicine(sku: str, session: Database, request: Request):
    with session.begin():
        record = require(session, Medicine, sku, "Medicine", lock=True)
        audit(session, request, "deactivate_medicine", "medicine", sku,
              before={"active": record.active}, after={"active": False})
        request.state.detailed_audit = True
        record.active = False
        return encode(record)


@router.get("/suppliers")
def suppliers(session: Database, paging: Page):
    stmt = search(select(Supplier), paging.q, Supplier.code, Supplier.name, Supplier.contact_name, Supplier.email)
    return paginate(session, stmt.order_by(Supplier.name, Supplier.code), paging)


@router.post("/suppliers", status_code=201)
def create_supplier(body: SupplierCreate, session: Database):
    return create(session, Supplier(**body.model_dump()), "That supplier code already exists")


@router.put("/suppliers/{code}")
def edit_supplier(code: str, body: SupplierFields, session: Database):
    with session.begin():
        record = require(session, Supplier, code, "Supplier", lock=True)
        for name, value in body.model_dump().items():
            setattr(record, name, value)
        return encode(record)


@router.post("/suppliers/{code}/medicines", status_code=201)
def link_supplier(code: str, body: SupplierLink, session: Database):
    with session.begin():
        require(session, Supplier, code, "Supplier")
        require(session, Medicine, body.sku, "Medicine", lock=True)
        values = {"supplier_code": code, "sku": body.sku}
        session.execute(insert(SupplierMedicine).values(**values).on_conflict_do_nothing())
        return values


def movement_query():
    return select(
        StockMovement.id, StockMovement.sku, Medicine.name, StockMovement.batch_number, StockMovement.kind,
        StockMovement.quantity, StockMovement.unit_price, StockMovement.supplier_code,
        StockMovement.occurred_at, StockMovement.expected_on,
    ).join(Medicine, Medicine.sku == StockMovement.sku)


@router.get("/suppliers/{code}")
def supplier(code: str, session: Database, paging: Page):
    result = encode(require(session, Supplier, code, "Supplier"))
    receipt = StockMovement
    scheduled = receipt.expected_on.is_not(None)
    received_on = cast(func.timezone("UTC", receipt.occurred_at), Date)
    totals = session.execute(select(
        func.count().label("receipts"),
        func.coalesce(func.sum(receipt.quantity), 0).label("units"),
        func.coalesce(func.sum(receipt.quantity * receipt.unit_price), 0).label("spend"),
        func.count().filter(scheduled).label("scheduled"),
        func.count().filter(scheduled, received_on <= receipt.expected_on).label("on_time"),
    ).where(receipt.supplier_code == code)).mappings().one()
    result["metrics"] = encode(dict(totals))
    products = select(Medicine.sku, Medicine.name, Medicine.active).join(SupplierMedicine).where(
        SupplierMedicine.supplier_code == code
    )
    result["products"] = encode([dict(row) for row in session.execute(products.order_by(Medicine.name)).mappings()])
    result["purchases"] = paginate(session, movement_query().where(receipt.supplier_code == code)
                                   .order_by(receipt.id.desc()), paging, mappings=True)
    return result


def batch_query():
    return select(Batch.batch_number, Batch.sku, Medicine.name, Batch.manufactured_on,
                  Batch.expires_on, Batch.quantity).join(Medicine)


@router.get("/batches")
def batches(session: Database, paging: Page, sku: str = ""):
    stmt = search(batch_query(), paging.q, Batch.batch_number, Batch.sku, Medicine.name)
    if sku:
        stmt = stmt.where(Batch.sku == sku)
    return paginate(session, stmt.order_by(Batch.expires_on, Batch.batch_number), paging, mappings=True)


@router.post("/batches", status_code=201)
def create_batch(body: BatchCreate, session: Database):
    if body.manufactured_on > today():
        raise HTTPException(422, "Manufacture date cannot be in the future")
    try:
        with session.begin():
            medicine_record = require(session, Medicine, body.sku, "Medicine", lock=True)
            if not medicine_record.active:
                raise HTTPException(409, "That medicine is inactive")
            record = Batch(**body.model_dump())
            session.add(record)
            session.flush()
            return encode(record)
    except IntegrityError as error:
        raise HTTPException(409, "That batch number already exists") from error


@router.get("/expiry")
def expiry(session: Database, paging: Page, window: Literal["30", "60", "90", "expired"] = "30"):
    current = today()
    stock = Batch.quantity > 0
    expired = Batch.expires_on < current
    upcoming = Batch.expires_on >= current
    due = expired if window == "expired" else upcoming & (Batch.expires_on <= current + timedelta(days=int(window)))
    stmt = search(batch_query(), paging.q, Batch.batch_number, Batch.sku, Medicine.name).where(stock, due)
    result = paginate(session, stmt.order_by(Batch.expires_on, Batch.batch_number), paging, mappings=True)
    totals = session.execute(select(
        func.count().filter(expired).label("expired"),
        *(func.count().filter(upcoming, Batch.expires_on <= current + timedelta(days=days)).label(f"days_{days}")
          for days in (30, 60, 90)),
    ).where(stock)).mappings().one()
    result.update(as_of=current.isoformat(), totals=dict(totals))
    return result


def inventory_query(current: date):
    quarantine = (select(Batch.sku, func.sum(Quarantine.quantity).label("units"))
                  .join(Quarantine, Quarantine.batch_number == Batch.batch_number)
                  .where(Quarantine.status == "Pending").group_by(Batch.sku).subquery())
    batch = select(
        Batch.sku,
        func.sum(Batch.quantity).label("on_hand"),
        func.sum(Batch.quantity).filter(Batch.expires_on >= current).label("available"),
    ).group_by(Batch.sku).subquery()
    on_hand = func.coalesce(batch.c.on_hand, 0)
    unexpired = func.coalesce(batch.c.available, 0)
    available = case((Medicine.active, unexpired), else_=0)
    status = case(
        (~Medicine.active, "inactive"), (available == 0, "out"),
        (available <= Medicine.reorder_level, "low"), else_="in_stock",
    )
    return select(
        Medicine.sku, Medicine.name, Medicine.category, Medicine.active, Medicine.reorder_level,
        on_hand.label("on_hand"), available.label("available"),
        func.coalesce(quarantine.c.units, 0).label("quarantined"), (on_hand - unexpired).label("expired"),
        (available * Medicine.purchase_price).label("valuation"), status.label("status"),
    ).outerjoin(batch, Medicine.sku == batch.c.sku).outerjoin(quarantine, Medicine.sku == quarantine.c.sku).subquery()


@router.get("/inventory")
def inventory(session: Database, paging: Page, status: Literal["all", "out", "low", "in_stock"] = "all"):
    stock = inventory_query(today()).c
    stmt = search(select(stock), paging.q, stock.sku, stock.name, stock.category)
    if status != "all":
        stmt = stmt.where(stock.status == status, stock.active)
    result = paginate(session, stmt.order_by(stock.name, stock.sku), paging, mappings=True)
    result["summary"] = encode(dict(session.execute(select(
        func.coalesce(func.sum(stock.valuation), 0).label("valuation"),
        func.coalesce(func.sum(stock.on_hand), 0).label("on_hand"),
        func.count().filter(stock.active, stock.status == "low").label("low"),
        func.count().filter(stock.active, stock.status == "out").label("out"),
    )).mappings().one()))
    return result


@router.get("/inventory/movements")
def movements(session: Database, paging: Page, kind: Literal["all", "receipt", "sale", "disposal", "return", "release", "quar_dispose"] = "all"):
    stmt = search(movement_query(), paging.q, StockMovement.sku, Medicine.name,
                  StockMovement.batch_number, StockMovement.supplier_code)
    if kind != "all":
        stmt = stmt.where(StockMovement.kind == kind)
    return paginate(session, stmt.order_by(StockMovement.id.desc()), paging, mappings=True)


@router.post("/inventory/receipts", status_code=201)
def receive(body: Receipt, session: Database, request: Request):
    with session.begin():
        batch = require(session, Batch, body.batch_number, "Batch")
        item = require(session, Medicine, batch.sku, "Medicine", lock=True)
        session.refresh(batch)
        if not item.active or not batch.manufactured_on <= today() <= batch.expires_on:
            raise HTTPException(409, "Receipts require an active medicine and an eligible batch")
        if session.get(SupplierMedicine, (body.supplier_code, item.sku)) is None:
            raise HTTPException(409, "Link the supplier to this medicine before receiving stock")
        if batch.quantity + body.quantity > 2_147_483_647:
            raise HTTPException(409, "Batch quantity would exceed its storage limit")
        previous = batch.quantity
        batch.quantity += body.quantity
        movement = StockMovement(sku=item.sku, kind="receipt", **body.model_dump())
        session.add(movement)
        session.flush()
        audit(session, request, "receive", "batch", batch.batch_number,
              before={"available": previous}, after={"available": batch.quantity, "movement_id": movement.id})
        request.state.detailed_audit = True
        return encode(movement)


@router.post("/inventory/issues", status_code=201)
def issue(body: Issue, session: Database, request: Request):
    demand(request.state.principal, "sales.write" if body.kind == "sale" else "inventory.write")
    with session.begin():
        item = require(session, Medicine, body.sku, "Medicine", lock=True)
        current = today()
        stmt = select(Batch).where(Batch.sku == item.sku, Batch.quantity > 0)
        if body.kind == "sale":
            if not item.active:
                raise HTTPException(409, "That medicine is inactive")
            stmt = stmt.where(Batch.expires_on >= current, Batch.manufactured_on <= current)
        else:
            stmt = stmt.where(Batch.batch_number == body.batch_number)
        stock = session.scalars(stmt.order_by(Batch.expires_on, Batch.batch_number)).all()
        if sum(batch.quantity for batch in stock) < body.quantity:
            raise HTTPException(409, "Insufficient eligible stock")
        remaining = body.quantity
        allocations = []
        price = item.selling_price if body.kind == "sale" else Decimal("0")
        for batch in stock:
            quantity = min(remaining, batch.quantity)
            for layer, units in consume(session, batch, quantity):
                movement = StockMovement(sku=item.sku, batch_number=batch.batch_number, kind=body.kind,
                                         quantity=units, unit_price=price)
                session.add(movement)
                session.flush()
                attribute(session, movement, layer)
                allocations.append(movement)
            remaining -= quantity
            if remaining == 0:
                break
        session.flush()
        if body.kind == "sale":
            session.add_all(SaleRecord(reference=f"POS-{movement.id}", sku=item.sku, sold_on=current,
                                      quantity=movement.quantity, unit_price=price, movement_id=movement.id)
                            for movement in allocations)
        audit(session, request, "issue", "medicine", item.sku,
              after={"kind": body.kind, "units": body.quantity,
                     "movements": [movement.id for movement in allocations]})
        request.state.detailed_audit = True
        return {"allocations": encode(allocations)}
