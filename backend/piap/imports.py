import json
from datetime import date, datetime, time, timezone
from hashlib import sha256
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from pydantic import Field, ValidationError, model_validator
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from piap.commerce_models import HistoricalSaleCost, ImportedReceipt, ImportRun
from piap.operations import Database, Page, encode, paginate, today
from piap.operations_models import Batch, Medicine, SaleRecord, StockMovement, Supplier, SupplierMedicine
from piap.operations_schemas import BatchCreate, Code, Input, MedicineCreate, Money, Receipt, SupplierCreate, Units
from piap.security import audit
from piap.tabular import MAX_UPLOAD, rows_from_upload, spreadsheet

router = APIRouter(prefix="/api/imports", tags=["Data import"])
Dataset = Literal["medicines", "suppliers", "sales", "batches", "purchases"]
Format = Literal["csv", "xlsx"]
Reference = Annotated[str, Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$")]


class HistoricalSale(Input):
    reference: Reference
    sku: Code
    sold_on: date
    quantity: Units
    unit_price: Money
    unit_cost: Money | None = None
    cost_source: Annotated[str, Field(min_length=1, max_length=150)] | None = None

    @model_validator(mode="after")
    def sourced_cost(self):
        if (self.unit_cost is None) != (self.cost_source is None):
            raise ValueError("Provide both the actual unit cost and its source, or leave both blank")
        return self


class PurchaseReceipt(Receipt):
    reference: Reference
    received_on: date


SPECS = {
    "medicines": (MedicineCreate, Medicine, "sku"),
    "suppliers": (SupplierCreate, Supplier, "code"),
    "sales": (HistoricalSale, SaleRecord, "reference"),
    "batches": (BatchCreate, Batch, "batch_number"),
    "purchases": (PurchaseReceipt, ImportedReceipt, "reference"),
}


@router.get("/columns/{dataset}")
def import_columns(dataset: Dataset):
    return [{"name": name, "required": field.is_required()}
            for name, field in SPECS[dataset][0].model_fields.items()]


@router.get("/templates/{dataset}")
def template(dataset: Dataset, fmt: Format = "csv"):
    return spreadsheet(f"piap-{dataset}-template", fmt, [list(SPECS[dataset][0].model_fields)])


@router.get("")
def history(session: Database, paging: Page):
    return paginate(session, select(ImportRun).order_by(ImportRun.imported_at.desc(), ImportRun.key), paging)


def mapped_rows(dataset, table, mapping):
    schema, _, key = SPECS[dataset]
    if not table:
        raise HTTPException(422, "The spreadsheet is empty")
    headers = [str(value).strip() for value in table[0]]
    if not headers or len(set(headers)) != len(headers) or "" in headers:
        raise HTTPException(422, "Column headers must be nonempty and unique")
    try:
        mapped = json.loads(mapping)
        if (not isinstance(mapped, dict) or any(field not in schema.model_fields or
                                               not isinstance(header, str) or header not in headers
                                               for field, header in mapped.items())):
            raise ValueError
        indices = {field: headers.index(mapped.get(field, field)) for field in schema.model_fields
                   if mapped.get(field, field) in headers}
        if len(set(indices.values())) != len(indices):
            raise ValueError
    except ValueError:
        raise HTTPException(422, "Map each destination field to a distinct source column") from None
    missing = [field for field, spec in schema.model_fields.items() if spec.is_required() and field not in indices]
    if missing:
        raise HTTPException(422, "Missing columns: " + ", ".join(missing))
    entries, errors, seen = [], [], {}
    duplicates = 0
    for index, row in enumerate(table[1:], 2):
        if not any(value is not None and str(value).strip() for value in row):
            continue
        try:
            values = {field: row[column] for field, column in indices.items()
                      if column < len(row) and row[column] is not None and str(row[column]).strip()}
            entry = schema.model_validate(values)
            identity = getattr(entry, key)
            if identity in seen:
                if seen[identity] != entry:
                    errors.append({"row": index, "message": "Conflicting values for the same key in this file"})
                else:
                    duplicates += 1
                continue
            seen[identity] = entry
            entries.append((index, entry))
        except ValidationError as error:
            errors.extend({"row": index, "message": f"{'.'.join(map(str, issue['loc'])) or 'row'}: {issue['msg']}"}
                          for issue in error.errors(include_input=False, include_context=False))
    if errors:
        raise HTTPException(422, errors[:50])
    if not entries:
        raise HTTPException(422, "No data rows")
    return entries, duplicates


def receipt_values(row):
    return {key: value for key, value in row.model_dump().items() if key not in {"reference", "received_on"}}


def apply_row(session, dataset, row):
    _, model, key = SPECS[dataset]
    existing = session.get(model, getattr(row, key))
    values = row.model_dump()
    if dataset == "sales":
        cost, source = values.pop("unit_cost"), values.pop("cost_source")
        if row.sold_on > today():
            raise ValueError("Sale date is in the future")
        if existing:
            old_cost = session.get(HistoricalSaleCost, row.reference)
            has_cost = (old_cost.unit_cost, old_cost.source) if old_cost else (None, None)
            return duplicate(existing, values, existing.movement_id is None and has_cost == (cost, source))
        session.add(SaleRecord(**values))
        session.flush()
        if cost is not None:
            session.add(HistoricalSaleCost(reference=row.reference, unit_cost=cost, source=source))
        return True
    if dataset == "purchases":
        if existing:
            movement = session.get(StockMovement, existing.movement_id)
            return duplicate(movement, receipt_values(row),
                             movement.occurred_at.astimezone(timezone.utc).date() == row.received_on)
        batch = session.get(Batch, row.batch_number)
        if not batch:
            raise ValueError("Batch does not exist")
        medicine = session.get(Medicine, batch.sku, with_for_update=True)
        session.refresh(batch)
        if (not medicine.active or not batch.manufactured_on <= row.received_on <= min(today(), batch.expires_on)
                or not session.get(SupplierMedicine, (row.supplier_code, batch.sku))):
            raise ValueError("Receipt needs an active SKU, a linked supplier, and a valid receipt date")
        if batch.quantity + row.quantity > 2_147_483_647:
            raise ValueError("Batch quantity would exceed its storage limit")
        batch.quantity += row.quantity
        movement = StockMovement(sku=batch.sku, kind="receipt", **receipt_values(row),
                                 occurred_at=datetime.combine(row.received_on, time.min, timezone.utc))
        session.add(movement)
        session.flush()
        session.add(ImportedReceipt(reference=row.reference, movement_id=movement.id))
        return True
    if existing:
        return duplicate(existing, values)
    session.add(model(**values))
    return True


def duplicate(existing, values, matches=True):
    if matches and all(getattr(existing, field) == value for field, value in values.items()):
        return False
    raise ValueError("The existing record has different values")


def process_import(session, dataset, entries, duplicates, digest, commit, request):
    try:
        with session.begin():
            # Imports serialise with one another. Lock receipt SKUs in ledger order.
            session.execute(text("SELECT pg_advisory_xact_lock(730410)"))
            prior = session.get(ImportRun, digest)
            if prior:
                return {"key": digest, "replayed": True, "inserted": 0,
                        "duplicates": len(entries) + duplicates, "preview": []}
            if dataset == "purchases":
                batches = [entry.batch_number for _, entry in entries]
                skus = select(Batch.sku).where(Batch.batch_number.in_(batches))
                session.execute(select(Medicine.sku).where(Medicine.sku.in_(skus))
                                .order_by(Medicine.sku.collate("C")).with_for_update()).all()
            inserted = 0
            for index, entry in entries:
                try:
                    inserted += apply_row(session, dataset, entry)
                    session.flush()
                except (ValueError, IntegrityError) as error:
                    message = str(error) if isinstance(error, ValueError) else "Record conflicts with database constraints"
                    raise HTTPException(422, [{"row": index, "message": message}]) from None
            duplicates += len(entries) - inserted
            if commit:
                session.add(ImportRun(key=digest, dataset=dataset, inserted=inserted, duplicates=duplicates))
                audit(session, request, "import_commit", dataset, digest,
                      after={"inserted": inserted, "duplicates": duplicates})
                request.state.detailed_audit = True
            else:
                session.rollback()
            return {"key": digest, "replayed": False, "inserted": inserted, "duplicates": duplicates,
                    "preview": [entry.model_dump(mode="json") for _, entry in entries[:20]]}
    except IntegrityError:
        raise HTTPException(409, "Records changed during the import. Recheck the preview.") from None


@router.post("/{dataset}")
async def import_data(dataset: Dataset, session: Database, request: Request, file: Annotated[UploadFile, File()],
                      mapping: Annotated[str, Form(max_length=8192)] = "{}",
                      commit: Annotated[bool, Form()] = False):
    content = await file.read(MAX_UPLOAD + 1)
    await file.close()
    if len(content) > MAX_UPLOAD:
        raise HTTPException(413, "Maximum upload size is 2 MiB")

    def process():
        entries, duplicates = mapped_rows(dataset, rows_from_upload(file.filename, content), mapping)
        canonical = json.dumps(sorted((entry.model_dump(mode="json") for _, entry in entries),
                                      key=lambda row: row[SPECS[dataset][2]]), sort_keys=True)
        key = sha256(f"{dataset}\n{canonical}".encode()).hexdigest()
        return process_import(session, dataset, entries, duplicates, key, commit, request)

    return await run_in_threadpool(process)
