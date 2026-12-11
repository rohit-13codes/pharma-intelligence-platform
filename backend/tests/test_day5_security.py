from datetime import timedelta
from decimal import Decimal
from ipaddress import IPv6Address
from secrets import token_urlsafe

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from piap.db import SessionLocal
from piap.integrity_models import CostLayer, Quarantine
from piap.main import app
from piap.operations import today
from piap.operations_models import Batch
from piap.security import ACCESS_COOKIE, REFRESH_COOKIE, encode_access, now
from piap.security_models import AuditEvent, User

ORIGIN = {"Origin": "http://127.0.0.1:5173"}


def authorized(actor):
    return {"Authorization": actor["bearer"]}


def login(api, actor, *, password=None):
    return api.post("/api/auth/login", headers=ORIGIN,
                    json={"username": actor["username"], "password": password or actor["password"]})


def test_password_hash_login_disabled_expiry_and_revocation(make_actor):
    actor = make_actor("viewer")
    disabled = make_actor("viewer", active=False)
    with SessionLocal() as session:
        digest = session.get(User, actor["id"]).password_hash
        assert digest.startswith("$argon2id$") and actor["password"] not in digest
    # Give each run a distinct peer so persisted rate-limit rows cannot affect it.
    with TestClient(app, client=(str(IPv6Address(actor["id"].int)), 18000)) as api:
        assert api.get("/api/dashboard").status_code == 401
        assert login(api, actor, password=token_urlsafe(16)).json() == login(api, disabled).json()
        accepted = login(api, actor)
        assert accepted.status_code == 200
        assert all("HttpOnly" in cookie and "SameSite=strict" in cookie
                   for cookie in accepted.headers.get_list("set-cookie"))
        assert api.get("/api/dashboard").status_code == 200
        expired = encode_access(actor["id"], actor["session_id"], now() - timedelta(seconds=1))
        assert api.get("/api/dashboard", headers={"Authorization": "Bearer " + expired}).status_code == 401
        issued = api.cookies[ACCESS_COOKIE]
        assert api.post("/api/auth/logout").status_code == 403
        assert api.post("/api/auth/logout", headers=ORIGIN).status_code == 204
        assert api.get("/api/dashboard", headers={"Authorization": "Bearer " + issued}).status_code == 401


def test_refresh_rotates_and_detects_reuse(make_actor):
    actor = make_actor("viewer")
    with TestClient(app, client=("127.0.0.81", 18100)) as api:
        assert login(api, actor).status_code == 200
        original = api.cookies[REFRESH_COOKIE]
        assert api.post("/api/auth/refresh", headers=ORIGIN).status_code == 200
        active = api.cookies[ACCESS_COOKIE]
        assert api.cookies[REFRESH_COOKIE] != original
        with TestClient(app) as previous:
            previous.cookies.set(REFRESH_COOKIE, original)
            assert previous.post("/api/auth/refresh", headers=ORIGIN).status_code == 401
        assert api.get("/api/dashboard", headers={"Authorization": "Bearer " + active}).status_code == 401


def test_login_limits_and_validation_redaction(make_actor):
    actor = make_actor("viewer")
    peer = ("127." + ".".join(str(ord(char)) for char in actor["username"][-3:]), 18200)
    with TestClient(app, client=peer) as api:
        wrong = token_urlsafe(20)
        for _ in range(5):
            assert login(api, actor, password=wrong).status_code == 401
        assert login(api, actor).status_code == 429
        misleading = token_urlsafe(150)
        invalid = login(api, actor, password=misleading)
        assert invalid.status_code == 422 and misleading not in invalid.text
    with SessionLocal() as session:
        recent = list(session.scalars(select(AuditEvent).where(AuditEvent.action == "login")
                                      .order_by(AuditEvent.id.desc()).limit(6)))
        assert all(row.after is None and row.before is None for row in recent)


def test_role_changes_admin_protection_and_append_only_audit(make_actor):
    admin = make_actor("administrator")
    viewer = make_actor("viewer")
    with TestClient(app) as api:
        assert api.get("/api/dashboard", headers=authorized(viewer)).status_code == 200
        for url in ("/api/commerce/financials", "/api/auth/audit", "/api/imports", "/api/reports/inventory"):
            assert api.get(url, headers=authorized(viewer)).status_code == 403
        uploaded = api.post("/api/imports/sales", headers=authorized(viewer),
                            files={"file": ("sales.csv", b"reference,sku\na,b")})
        assert uploaded.status_code == 403
        escalate = {"active": True, "roles": ["administrator"]}
        assert api.put(f'/api/auth/users/{viewer["id"]}', json=escalate, headers=authorized(viewer)).status_code == 403
        assert api.put("/api/auth/roles/viewer", json={"permissions": ["users.manage"]},
                       headers=authorized(admin)).status_code == 422
        assert api.put(f'/api/auth/users/{admin["id"]}', json={"roles": ["viewer"], "active": False},
                       headers=authorized(admin)).status_code == 409
        new_password = token_urlsafe(22)
        created = api.post("/api/auth/users", headers=authorized(admin), json={
            "username": "created-" + token_urlsafe(6), "password": new_password, "roles": ["pharmacist"],
        })
        assert created.status_code == 201 and new_password not in created.text
        changed = api.put(f'/api/auth/users/{viewer["id"]}', json={"active": False, "roles": ["viewer"]},
                          headers=authorized(admin))
        assert changed.status_code == 200
        assert api.get("/api/dashboard", headers=authorized(viewer)).status_code == 401
        events = api.get("/api/auth/audit", params={"actor": str(admin["id"]), "action": "create_user"},
                         headers=authorized(admin))
        assert events.json()["items"][0]["actor_id"] == str(admin["id"])
        assert events.json()["items"][0]["correlation_id"] == created.headers["x-request-id"]
        assert new_password not in events.text
    with pytest.raises(DBAPIError) as denied_audit_update:
        with SessionLocal.begin() as session:
            session.execute(text("UPDATE audit_events SET action = action WHERE actor_id = :actor"), {"actor": admin["id"]})
    evidence = denied_audit_update.value.orig
    assert evidence.sqlstate == "42501" or (evidence.sqlstate == "P0001" and "append-only" in str(evidence))


def test_password_change_invalidates_other_sessions(make_actor):
    actor = make_actor("pharmacist")
    next_password = token_urlsafe(26)
    with TestClient(app, client=("127.0.0.82", 18300)) as api:
        response = api.post("/api/auth/password", headers=authorized(actor),
                            json={"current_password": actor["password"], "new_password": next_password})
        assert response.status_code == 204
        assert api.get("/api/dashboard", headers=authorized(actor)).status_code == 401
        assert login(api, actor, password=next_password).status_code == 200


def request_json(api, path, payload, actor, status):
    result = api.post("/api" + path, json=payload, headers=authorized(actor))
    assert result.status_code == status, result.text
    return result.json() if result.content else None


def medicine_setup(api, admin):
    code = "D5-" + token_urlsafe(8).upper().replace("-", "A").replace("_", "B")
    medicine = {"sku": code, "name": "Demo medicine", "generic_name": "Demo", "brand": "Demo",
                "category": "Verification", "manufacturer": "Demo", "purchase_price": 1, "selling_price": 5,
                "reorder_level": 2}
    request_json(api, "/medicines", medicine, admin, 201)
    request_json(api, "/suppliers", {"code": code, "name": "Demo supplier", "contact_name": "Demo",
                 "email": "qa@example.com", "phone": "555-0100", "address": "Demo"}, admin, 201)
    request_json(api, f"/suppliers/{code}/medicines", {"sku": code}, admin, 201)
    request_json(api, "/batches", {"batch_number": code, "sku": code, "manufactured_on": str(today() - timedelta(days=1)),
                                  "expires_on": str(today() + timedelta(days=30))}, admin, 201)
    return code


def test_purchase_independent_approval_rejection_and_permission(make_actor):
    admin, manager, creator, viewer = [make_actor(role) for role in
                                      ("administrator", "manager", "inventory_manager", "viewer")]
    with TestClient(app) as api:
        code = medicine_setup(api, admin)
        def pending(actor):
            order = request_json(api, "/commerce/purchase-orders", {"supplier_code": code, "expected_on": str(today()),
                                 "items": [{"sku": code, "quantity": 3, "unit_cost": 2}]}, actor, 201)
            path = "/commerce/purchase-orders/" + order["number"] + "/status"
            request_json(api, path, {"status": "Pending"}, actor, 200)
            return path
        first = pending(admin)
        request_json(api, first, {"status": "Approved"}, admin, 403)
        request_json(api, first, {"status": "Approved"}, viewer, 403)
        approved = request_json(api, first, {"status": "Approved"}, manager, 200)
        assert approved["decision"]["actor_id"] == str(manager["id"])
        assert approved["decision"]["decided_at"]
        second = pending(creator)
        request_json(api, second, {"status": "Approved"}, creator, 403)
        request_json(api, second, {"status": "Rejected"}, manager, 422)
        rejected = request_json(api, second, {"status": "Rejected", "reason": "Fictional cost dispute"}, manager, 200)
        assert rejected["status"] == "Rejected" and rejected["decision"]["reason"] == "Fictional cost dispute"
        request_json(api, second, {"status": "Ordered"}, creator, 409)


def test_quarantine_and_cost_layers_reconcile(make_actor):
    admin, pharmacist, manager = [make_actor(role) for role in ("administrator", "pharmacist", "manager")]
    with TestClient(app) as api:
        code = medicine_setup(api, admin)
        for cost in ("2.00", "4.00"):
            request_json(api, "/inventory/receipts", {"batch_number": code, "supplier_code": code,
                         "quantity": 2, "unit_price": cost}, admin, 201)
        def sell(qty, expected):
            return request_json(api, "/commerce/invoices", {"items": [{"sku": code, "quantity": qty,
                                                                      "unit_price": "5.00"}]}, pharmacist, expected)
        invoice = sell(3, 201)
        assert invoice["cogs"] == "8.00"
        assert [row["unit_cost"] for row in invoice["items"]] == ["2.00", "4.00"]
        reference = invoice["items"][0]["reference"]
        path = "/commerce/invoices/" + invoice["number"] + "/returns"
        returned = {"return_key": "FIRST", "reason": "Unopened demo return", "condition": "sealed",
                    "items": [{"reference": reference, "quantity": 1}]}
        request_json(api, path, returned, pharmacist, 403)
        request_json(api, path, returned, manager, 201)
        sell(2, 409)
        with SessionLocal() as session:
            held = session.scalar(select(Quarantine).where(Quarantine.invoice_number == invoice["number"]))
            assert held.status == "Pending" and held.unit_cost == 2
            assert session.get(Batch, code).quantity == 1
            inspect = "/quarantine/" + str(held.movement_id) + "/inspection"
        request_json(api, inspect, {"disposition": "release", "note": "Sealed fictional pack"}, pharmacist, 403)
        request_json(api, inspect, {"disposition": "release", "note": "Sealed fictional pack"}, manager, 200)
        later = sell(2, 201)
        assert later["cogs"] == "6.00"
        with SessionLocal() as session:
            balances = session.scalars(select(CostLayer.available).where(CostLayer.batch_number == code)).all()
            assert sum(balances) == session.get(Batch, code).quantity == 0
        response = api.get("/api/commerce/financials", params={"start": str(today()), "end": str(today())},
                           headers=authorized(admin))
        line = next(row for row in response.json()["products"] if row["group"] == code)
        assert (line["revenue"], line["cogs"], line["gross_profit"]) == ("20.00", "12.00", "8.00")
        disposal_before = Decimal(response.json()["summary"]["quarantine_disposal_cost"])
        request_json(api, path, {**returned, "return_key": "SECOND", "condition": "damaged"}, manager, 201)
        with SessionLocal() as session:
            damage = session.scalar(select(Quarantine).where(Quarantine.invoice_number == invoice["number"],
                                                              Quarantine.condition == "damaged"))
            inspect = "/quarantine/" + str(damage.movement_id) + "/inspection"
        request_json(api, inspect, {"disposition": "release", "note": "Damage found"}, manager, 409)
        request_json(api, inspect, {"disposition": "dispose", "note": "Damage documented"}, manager, 200)
        sell(1, 409)
        response = api.get("/api/commerce/financials", params={"start": str(today()), "end": str(today())},
                           headers=authorized(admin)).json()
        assert Decimal(response["summary"]["quarantine_disposal_cost"]) - disposal_before == Decimal("2.00")
        line = next(row for row in response["products"] if row["group"] == code)
        assert (line["revenue"], line["cogs"], line["gross_profit"]) == ("15.00", "10.00", "5.00")
