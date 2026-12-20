from datetime import date, datetime, timezone, timedelta
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.domain.rules import compatible, priority, GROUPS, is_expired
from app.services.thresholds import institution, resolve_threshold, ConfigurationIncomplete
from collections import Counter
import json


def logistics_audit(session, transfer, operation, previous, following, unit_id=None, extra=None):
    details = {
        'transfer_id': transfer['transfer_id'],
        'source_institution_id': transfer['source_institution_id'],
        'destination_institution_id': transfer['destination_institution_id'],
        'operation': operation, 'previous_transfer_state': previous,
        'new_transfer_state': following, 'correlation_id': transfer['request_id'],
    }
    if extra:
        details.update(extra)
    state = session.execute(text('SELECT state FROM blood_units WHERE id=:id'), {'id': unit_id}).scalar() if unit_id else 'disponible'
    session.execute(text("""INSERT INTO audit_events(unit_id,previous_state,new_state,reason,request_id,institution_id,source,logistics)
        VALUES (:unit,:previous,:following,:reason,:correlation,:institution,'network.lifecycle',CAST(:details AS jsonb))"""),
        {'unit': unit_id, 'reason': operation, 'correlation': transfer['request_id'],
         'institution': transfer['source_institution_id'], 'details': json.dumps(details),
         'previous': state if unit_id else None, 'following': 'reservada' if operation == 'reserve' else state})


def institutions(session):
    return [
        dict(r)
        for r in session.execute(
            text("SELECT code,name,region_code,commune_code FROM institutions ORDER BY code")
        ).mappings()
    ]


def transferable_candidates(session, code, group, component, reference, lock=False):
    if component != 'globulos_rojos' or group not in GROUPS:
        raise ValueError('la red requiere globulos rojos y un grupo valido')
    owner = institution(session, code, lock=lock)
    # Fixed group order, global threshold locks before inventory locks.
    policies = {g: resolve_threshold(session, code, g, lock=lock) for g in sorted(GROUPS)}
    rows = session.execute(text('''SELECT id,unit_id,blood_group,expiration_date FROM blood_units
        WHERE owner_institution_id=:owner AND component=:component AND state='disponible'
        AND expiration_date>:reference ORDER BY id''' + (' FOR UPDATE' if lock else '')),
        {'owner': owner['id'], 'component': component, 'reference': reference}).mappings().all()
    compatible_rows = [r for r in rows if compatible(r['blood_group'], group, component)]
    compatible_rows.sort(key=lambda r: (priority(r['blood_group'], group), r['expiration_date'], r['unit_id']))
    stock = Counter(r['blood_group'] for r in compatible_rows)
    budget = {g: max(0, count - policies[g]['effective_threshold']) if policies[g]['configured'] else 0 for g, count in stock.items()}
    candidates = []
    for row in compatible_rows:
        if budget[row['blood_group']] > 0:
            candidates.append(row)
            budget[row['blood_group']] -= 1
    detail = [{**policies[g], 'available': stock[g]} for g in sorted(stock)]
    return compatible_rows, candidates, detail


def availability(
    session: Session, requester: str, group: str, component: str, quantity: int, reference: date
):
    institution(session, requester)
    result = []
    for owner in session.execute(text('SELECT code,name FROM institutions WHERE code<>:requester ORDER BY code'), {'requester': requester}).mappings().all():
        rows, candidates, policies = transferable_candidates(session, owner['code'], group, component, reference)
        if not rows:
            continue
        result.append({'institution_code': owner['code'], 'institution_name': owner['name'],
                       'compatible_available': len(rows), 'transferable': min(quantity, len(candidates)),
                       'protected': len(rows)-len(candidates), 'deficit': max(0, quantity-len(candidates)),
                       'candidate_expirations': [r['expiration_date'] for r in candidates[:quantity]],
                       'thresholds': policies, 'configuration_incomplete': any(not p['configured'] for p in policies)})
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
    transfer = session.execute(text('SELECT * FROM network_transfers WHERE transfer_id=:id'), {'id': tid}).mappings().one()
    logistics_audit(session, transfer, 'create', None, 'SOLICITADA')
    session.commit()
    return {"transfer_id": tid, "status": "SOLICITADA"}


def reserve_transfer(session, transfer_id, reference, now=None):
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
    code = session.execute(text('SELECT code FROM institutions WHERE id=:id'), {'id': tr['source_institution_id']}).scalar_one()
    _, candidates, policies = transferable_candidates(session, code, tr['recipient_group'], tr['component'], reference, lock=True)
    take = len(candidates)
    if take < tr["quantity"]:
        if any(not p['configured'] for p in policies):
            raise ConfigurationIncomplete('configuracion de umbrales incompleta; unidades sin umbral no transferibles')
        raise ValueError(f"stock transferible insuficiente: {take}")
    now = now or datetime.now(timezone.utc)
    for row in candidates[: tr["quantity"]]:
        logistics_audit(session, tr, 'reserve', 'SOLICITADA', 'RESERVADA', row['id'], extra={'thresholds': policies})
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
        "thresholds": policies,
    }


def get_transfer(session, transfer_id):
    row = session.execute(
        text("SELECT transfer_id, request_id, state, quantity, created_at, reserved_at, dispatched_at, received_at, cancel_reason FROM network_transfers WHERE transfer_id=:t"),
        {"t": transfer_id},
    ).mappings().first()
    if not row:
        raise ValueError("transferencia inexistente")
    return dict(row)


def dispatch_transfer(session, transfer_id, reference, now=None):
    now = now or datetime.now(timezone.utc)
    row = session.execute(text("SELECT * FROM network_transfers WHERE transfer_id=:t FOR UPDATE"), {"t": transfer_id}).mappings().first()
    if not row or row["state"] != "RESERVADA":
        raise ValueError("la transferencia no está reservada")
    if row["reserved_at"] and row["reserved_at"] <= now - timedelta(hours=24):
        raise ValueError("la reserva logística ha expirado")
    expired = session.execute(text("""SELECT u.id FROM network_transfer_units tu JOIN blood_units u ON u.id=tu.unit_id WHERE tu.transfer_id=:id AND u.expiration_date<=:ref FOR UPDATE"""), {"id": row["id"], "ref": reference}).scalars().all()
    if expired:
        raise ValueError("la transferencia contiene unidades vencidas")
    session.execute(text("UPDATE network_transfers SET state='EN_TRANSITO',dispatched_at=:now WHERE id=:id"), {"now": now, "id": row["id"]})
    logistics_audit(session, row, 'dispatch', 'RESERVADA', 'EN_TRANSITO')
    session.commit()
    return {"transfer_id": transfer_id, "status": "EN_TRANSITO"}


def receive_transfer(session, transfer_id, reference, now=None):
    row = session.execute(text("SELECT * FROM network_transfers WHERE transfer_id=:t FOR UPDATE"), {"t": transfer_id}).mappings().first()
    if not row or row["state"] != "EN_TRANSITO":
        raise ValueError("la transferencia no está en tránsito")
    unit_ids = session.execute(text("SELECT unit_id FROM network_transfer_units WHERE transfer_id=:id"), {"id": row["id"]}).scalars().all()
    for unit_id in unit_ids:
        unit = session.execute(text("SELECT state,expiration_date FROM blood_units WHERE id=:id FOR UPDATE"), {"id": unit_id}).mappings().first()
        new_state = "descartada" if is_expired(unit["expiration_date"], reference) else "disponible"
        logistics_audit(session, row, 'receive', 'EN_TRANSITO', 'RECIBIDA', unit_id)
        session.execute(text("UPDATE blood_units SET owner_institution_id=:dst,state=:state,reservation_at=NULL WHERE id=:id"), {"dst": row["destination_institution_id"], "state": new_state, "id": unit_id})
        session.execute(text("INSERT INTO audit_events(unit_id,previous_state,new_state,reason,source) VALUES (:id,'reservada',:state,'recepción de transferencia','network')"), {"id": unit_id, "state": new_state})
    now = now or datetime.now(timezone.utc)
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
            state = "descartada" if is_expired(unit["expiration_date"], reference) else "disponible"
            session.execute(text("UPDATE blood_units SET state=:state,reservation_at=NULL WHERE id=:id"), {"state": state, "id": unit_id})
    session.execute(text("UPDATE network_transfers SET state='CANCELADA',cancel_reason=:reason WHERE id=:id"), {"reason": reason, "id": row["id"]})
    logistics_audit(session, row, 'cancel', row['state'], 'CANCELADA')
    session.commit()
    return {"transfer_id": transfer_id, "status": "CANCELADA"}


def expire_transfers(session, reference_time=None, reference=None):
    """Expira reservas logísticas después de 24 horas; no toca EN_TRANSITO."""
    now = reference_time or datetime.now(timezone.utc)
    if reference is None:
        raise ValueError('fecha de evaluacion explicita requerida')
    cutoff = now - timedelta(hours=24)
    rows = session.execute(text("SELECT * FROM network_transfers WHERE state='RESERVADA' AND reserved_at <= :cutoff FOR UPDATE"), {"cutoff": cutoff}).mappings().all()
    expired = []
    for row in rows:
        unit_ids = session.execute(text("SELECT unit_id FROM network_transfer_units WHERE transfer_id=:id"), {"id": row["id"]}).scalars().all()
        for unit_id in unit_ids:
            unit = session.execute(text("SELECT state,expiration_date FROM blood_units WHERE id=:id FOR UPDATE"), {"id": unit_id}).mappings().first()
            state = "descartada" if is_expired(unit["expiration_date"], reference) else "disponible"
            session.execute(text("UPDATE blood_units SET state=:state,reservation_at=NULL WHERE id=:id"), {"state": state, "id": unit_id})
            session.execute(text("INSERT INTO audit_events(unit_id,previous_state,new_state,reason,source) VALUES (:id,'reservada',:state,'expiración de transferencia','network')"), {"id": unit_id, "state": state})
        session.execute(text("UPDATE network_transfers SET state='EXPIRADA' WHERE id=:id"), {"id": row["id"]})
        logistics_audit(session, row, 'expire', 'RESERVADA', 'EXPIRADA')
        expired.append(row["transfer_id"])
    session.commit()
    return {"expired": expired}
