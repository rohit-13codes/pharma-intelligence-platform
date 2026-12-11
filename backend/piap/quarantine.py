from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field
from sqlalchemy import select

from piap.integrity_models import CostLayer, LayerAllocation, Quarantine
from piap.operations import Database, Page, encode, paginate, require, today
from piap.operations_models import Batch, Medicine, StockMovement
from piap.operations_schemas import Input
from piap.security import audit, now

router = APIRouter(prefix="/api/quarantine", tags=["Return quarantine"])


class Inspection(Input):
    disposition: Literal["release", "dispose"]
    note: Annotated[str, Field(min_length=1, max_length=250)]


@router.get("")
def quarantine_list(session: Database, page: Page, status: Literal["Pending", "Released", "Disposed"] | None = None):
    stmt = select(Quarantine)
    if status:
        stmt = stmt.where(Quarantine.status == status)
    if page.q:
        stmt = stmt.where(Quarantine.batch_number.icontains(page.q, autoescape=True))
    return paginate(session, stmt.order_by(Quarantine.movement_id.desc()), page)


@router.post("/{movement_id}/inspection")
def inspect_return(movement_id: int, body: Inspection, request: Request, session: Database):
    with session.begin():
        item = require(session, Quarantine, movement_id, "Quarantined return", lock=True)
        if item.status != "Pending":
            raise HTTPException(409, "This return already has a final disposition")
        batch = require(session, Batch, item.batch_number, "Batch")
        medicine = require(session, Medicine, batch.sku, "Medicine", lock=True)
        session.refresh(batch)
        releasing = body.disposition == "release"
        if releasing and (item.condition != "sealed" or not medicine.active or batch.expires_on < today()
                          or batch.quantity + item.quantity > 2_147_483_647):
            raise HTTPException(409, "Only sealed, active and unexpired stock within capacity can be released")
        movement = StockMovement(batch_number=batch.batch_number, sku=batch.sku,
                                 kind="release" if releasing else "quar_dispose",
                                 quantity=item.quantity, unit_price=item.unit_cost or 0)
        session.add(movement)
        session.flush()
        if releasing:
            batch.quantity += item.quantity
            session.add(CostLayer(batch_number=batch.batch_number, origin_movement_id=movement.id,
                                  quantity=item.quantity, available=item.quantity, unit_cost=item.unit_cost))
        item.status = "Released" if releasing else "Disposed"
        item.inspector_id = request.state.principal.user_id
        item.inspected_at = now()
        item.inspection_note = body.note
        item.disposition_id = movement.id
        audit(session, request, "inspect_return", "quarantine", item.movement_id,
              before={"status": "Pending"}, after={"status": item.status, "units": item.quantity})
        request.state.detailed_audit = True
        return encode(item)
