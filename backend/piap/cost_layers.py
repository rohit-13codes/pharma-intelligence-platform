"""Receipt layer allocation within a locked FEFO batch."""

from fastapi import HTTPException
from sqlalchemy import select

from piap.integrity_models import CostLayer, LayerAllocation


def consume(session, batch, quantity):
    layers = session.scalars(select(CostLayer).where(CostLayer.batch_number == batch.batch_number,
                                                     CostLayer.available > 0)
                             .order_by(CostLayer.id).with_for_update()).all()
    layer_units = sum(layer.available for layer in layers)
    if layer_units > batch.quantity:
        raise HTTPException(409, "Stock reconciliation is required before issuing this batch")
    if layer_units < batch.quantity:
        # Opening balance without verifiable movement provenance.
        missing = batch.quantity - layer_units
        layer = CostLayer(batch_number=batch.batch_number, quantity=missing, available=missing)
        session.add(layer)
        session.flush()
        layers.insert(0, layer)
    result = []
    for layer in layers:
        used = min(quantity, layer.available)
        layer.available -= used
        result.append((layer, used))
        quantity -= used
        if not quantity:
            break
    batch.quantity -= sum(used for _, used in result)
    return result


def attribute(session, movement, layer):
    session.add(LayerAllocation(movement_id=movement.id, layer_id=layer.id))
