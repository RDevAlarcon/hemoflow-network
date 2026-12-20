from datetime import date, datetime, timezone
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.domain.rules import compatible, priority


def institutions(session):
    return [
        dict(r)
        for r in session.execute(
            text("SELECT code,name,region_code,commune_code FROM institutions ORDER BY code")
        ).mappings()
    ]


def availability(
    session: Session, requester: str, group: str, component: str, quantity: int, reference: date
):
    rows = (
        session.execute(
            text("""SELECT i.code,i.name,i.region_code,i.commune_code,u.id,u.unit_id,u.blood_group,u.expiration_date,t.minimum_stock
      FROM institutions i JOIN blood_units u ON u.owner_institution_id=i.id LEFT JOIN thresholds t ON t.component=u.component AND t.blood_group=u.blood_group
      WHERE i.code<>:requester AND u.component=:component AND u.state='disponible' AND u.expiration_date>:ref"""),
            {"requester": requester, "component": component, "ref": reference},
        )
        .mappings()
        .all()
    )
    result = []
    for code in sorted({r["code"] for r in rows}):
        own = [
            r for r in rows if r["code"] == code and compatible(r["blood_group"], group, component)
        ]
        own.sort(
            key=lambda r: (priority(r["blood_group"], group), r["expiration_date"], r["unit_id"])
        )
        stock = len(own)
        safety = (
            int(own[0]["minimum_stock"] or 0)
            if own and own[0]["minimum_stock"] is not None
            else None
        )
        transferable = max(0, stock - safety) if safety is not None else 0
        result.append(
            {
                "institution_code": code,
                "institution_name": own[0]["name"],
                "compatible_available": stock,
                "transferable": min(quantity, transferable),
                "protected": stock - transferable,
                "deficit": max(0, quantity - transferable),
                "candidate_expirations": [r["expiration_date"] for r in own[:transferable]],
            }
        )
    return result


def create_transfer(session, request_id, source, destination, group, component, quantity):
    if source == destination:
        raise ValueError("origen y destino deben ser distintos")
    existing = session.execute(
        text("SELECT transfer_id FROM network_transfers WHERE request_id=:r"), {"r": request_id}
    ).scalar()
    if existing:
        return {"transfer_id": existing, "status": "idempotent"}
    src = session.execute(text("SELECT id FROM institutions WHERE code=:c"), {"c": source}).scalar()
    dst = session.execute(
        text("SELECT id FROM institutions WHERE code=:c"), {"c": destination}
    ).scalar()
    if not src or not dst:
        raise ValueError("institución inexistente")
    tid = f"TRF-{request_id}"
    session.execute(
        text(
            "INSERT INTO network_transfers(transfer_id,request_id,source_institution_id,destination_institution_id,recipient_group,component,quantity,state) VALUES (:t,:r,:s,:d,:g,:c,:q,'SOLICITADA')"
        ),
        {"t": tid, "r": request_id, "s": src, "d": dst, "g": group, "c": component, "q": quantity},
    )
    session.commit()
    return {"transfer_id": tid, "status": "SOLICITADA"}


def reserve_transfer(session, transfer_id, reference):
    tr = (
        session.execute(
            text("SELECT * FROM network_transfers WHERE transfer_id=:t FOR UPDATE"),
            {"t": transfer_id},
        )
        .mappings()
        .first()
    )
    if not tr or tr["state"] != "SOLICITADA":
        raise ValueError("transferencia no solicitada")
    rows = (
        session.execute(
            text(
                """SELECT u.id,u.unit_id,u.blood_group,u.expiration_date,t.minimum_stock FROM blood_units u LEFT JOIN thresholds t ON t.component=u.component AND t.blood_group=u.blood_group WHERE u.owner_institution_id=:src AND u.component=:c AND u.state='disponible' AND u.expiration_date>:ref FOR UPDATE"""
            ),
            {"src": tr["source_institution_id"], "c": tr["component"], "ref": reference},
        )
        .mappings()
        .all()
    )
    candidates = [
        r for r in rows if compatible(r["blood_group"], tr["recipient_group"], tr["component"])
    ]
    candidates.sort(
        key=lambda r: (
            priority(r["blood_group"], tr["recipient_group"]),
            r["expiration_date"],
            r["unit_id"],
        )
    )
    safety = (
        int(candidates[0]["minimum_stock"] or 0)
        if candidates and candidates[0]["minimum_stock"] is not None
        else 0
    )
    take = max(0, len(candidates) - safety)
    if take < tr["quantity"]:
        raise ValueError(f"stock transferible insuficiente: {take}")
    now = datetime.now(timezone.utc)
    for row in candidates[: tr["quantity"]]:
        session.execute(
            text("UPDATE blood_units SET state='reservada',reservation_at=:now WHERE id=:id"),
            {"now": now, "id": row["id"]},
        )
        session.execute(
            text("INSERT INTO network_transfer_units(transfer_id,unit_id) VALUES (:t,:u)"),
            {"t": tr["id"], "u": row["id"]},
        )
    session.execute(
        text("UPDATE network_transfers SET state='RESERVADA',reserved_at=:now WHERE id=:id"),
        {"now": now, "id": tr["id"]},
    )
    session.commit()
    return {
        "transfer_id": transfer_id,
        "status": "RESERVADA",
        "units": [r["unit_id"] for r in candidates[: tr["quantity"]]],
    }


def get_transfer(session, transfer_id):
    row = session.execute(
        text("SELECT transfer_id, request_id, state, quantity, created_at, reserved_at, dispatched_at, received_at, cancel_reason FROM network_transfers WHERE transfer_id=:t"),
        {"t": transfer_id},
    ).mappings().first()
    if not row:
        raise ValueError("transferencia inexistente")
    return dict(row)


def dispatch_transfer(session, transfer_id, reference):
    row = session.execute(text("SELECT * FROM network_transfers WHERE transfer_id=:t FOR UPDATE"), {"t": transfer_id}).mappings().first()
    if not row or row["state"] != "RESERVADA":
        raise ValueError("la transferencia no está reservada")
    expired = session.execute(text("""SELECT u.id FROM network_transfer_units tu JOIN blood_units u ON u.id=tu.unit_id WHERE tu.transfer_id=:id AND u.expiration_date<=:ref FOR UPDATE"""), {"id": row["id"], "ref": reference}).scalars().all()
    if expired:
        raise ValueError("la transferencia contiene unidades vencidas")
    now = datetime.now(timezone.utc)
    session.execute(text("UPDATE network_transfers SET state='EN_TRANSITO',dispatched_at=:now WHERE id=:id"), {"now": now, "id": row["id"]})
    session.commit()
    return {"transfer_id": transfer_id, "status": "EN_TRANSITO"}


def receive_transfer(session, transfer_id, reference):
    row = session.execute(text("SELECT * FROM network_transfers WHERE transfer_id=:t FOR UPDATE"), {"t": transfer_id}).mappings().first()
    if not row or row["state"] != "EN_TRANSITO":
        raise ValueError("la transferencia no está en tránsito")
    unit_ids = session.execute(text("SELECT unit_id FROM network_transfer_units WHERE transfer_id=:id"), {"id": row["id"]}).scalars().all()
    for unit_id in unit_ids:
        unit = session.execute(text("SELECT state,expiration_date FROM blood_units WHERE id=:id FOR UPDATE"), {"id": unit_id}).mappings().first()
        new_state = "descartada" if unit["expiration_date"] <= reference else "disponible"
        session.execute(text("UPDATE blood_units SET owner_institution_id=:dst,state=:state,reservation_at=NULL WHERE id=:id"), {"dst": row["destination_institution_id"], "state": new_state, "id": unit_id})
        session.execute(text("INSERT INTO audit_events(unit_id,previous_state,new_state,reason,source) VALUES (:id,'reservada',:state,'recepción de transferencia','network')"), {"id": unit_id, "state": new_state})
    now = datetime.now(timezone.utc)
    session.execute(text("UPDATE network_transfers SET state='RECIBIDA',received_at=:now WHERE id=:id"), {"now": now, "id": row["id"]})
    session.commit()
    return {"transfer_id": transfer_id, "status": "RECIBIDA", "units": unit_ids}


def cancel_transfer(session, transfer_id, reference, reason="cancelación solicitada"):
    row = session.execute(text("SELECT * FROM network_transfers WHERE transfer_id=:t FOR UPDATE"), {"t": transfer_id}).mappings().first()
    if not row or row["state"] not in ("SOLICITADA", "RESERVADA"):
        raise ValueError("la transferencia no puede cancelarse en su estado actual")
    if row["state"] == "RESERVADA":
        for unit_id in session.execute(text("SELECT unit_id FROM network_transfer_units WHERE transfer_id=:id"), {"id": row["id"]}).scalars().all():
            unit = session.execute(text("SELECT state,expiration_date FROM blood_units WHERE id=:id FOR UPDATE"), {"id": unit_id}).mappings().first()
            state = "descartada" if unit["expiration_date"] <= reference else "disponible"
            session.execute(text("UPDATE blood_units SET state=:state,reservation_at=NULL WHERE id=:id"), {"state": state, "id": unit_id})
    session.execute(text("UPDATE network_transfers SET state='CANCELADA',cancel_reason=:reason WHERE id=:id"), {"reason": reason, "id": row["id"]})
    session.commit()
    return {"transfer_id": transfer_id, "status": "CANCELADA"}
