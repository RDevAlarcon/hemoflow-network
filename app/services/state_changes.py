"""Atomic unit state changes and auditable, mandatory expiry cleanup."""

import json

from sqlalchemy import text

from app.domain.rules import is_expired, transition


def change_state(session, unit, target, reason, source, reference, now, request_id=None):
    transition(unit["state"], target)
    session.execute(
        text("UPDATE blood_units SET state=:state,reservation_at=NULL WHERE id=:id"),
        {"state": target, "id": unit["id"]},
    )
    session.execute(
        text("""INSERT INTO audit_events
        (unit_id,previous_state,new_state,occurred_at,reason,request_id,institution_id,source,logistics)
        VALUES (:id,:previous,:target,:now,:reason,:request,:institution,:source,CAST(:details AS jsonb))"""),
        {
            "id": unit["id"],
            "previous": unit["state"],
            "target": target,
            "now": now,
            "reason": reason,
            "request": request_id,
            "institution": unit["owner_institution_id"],
            "source": source,
            "details": json.dumps(
                {"unit_id": unit["unit_id"], "evaluation_date": reference.isoformat()}
            ),
        },
    )


def discard_expired(session, reference, now, source, request_id=None):
    rows = (
        session.execute(
            text("""SELECT id,unit_id,state,owner_institution_id,expiration_date
        FROM blood_units WHERE state IN ('disponible','reservada') AND expiration_date<=:reference
        ORDER BY id FOR UPDATE"""),
            {"reference": reference},
        )
        .mappings()
        .all()
    )
    discarded = []
    for unit in rows:
        if is_expired(unit["expiration_date"], reference):
            change_state(
                session,
                unit,
                "descartada",
                "unidad vencida en evaluacion",
                source,
                reference,
                now,
                request_id,
            )
            session.execute(
                text(
                    "UPDATE reservations SET released_at=:now WHERE unit_id=:id AND released_at IS NULL"
                ),
                {"now": now, "id": unit["id"]},
            )
            discarded.append(unit["unit_id"])
    return discarded
