from datetime import date
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.domain.rules import GROUPS, is_expired
from app.services.thresholds import resolve_threshold

EXPIRY_WINDOWS = {"globulos_rojos": 3, "plasma": 3, "plaquetas": 1}


def expiry_alerts(session: Session, reference: date) -> list[dict]:
    rows = (
        session.execute(
            text("""SELECT unit_id,blood_group,component,extraction_date,expiration_date,state
        FROM blood_units WHERE state IN ('disponible','reservada') ORDER BY expiration_date,unit_id""")
        )
        .mappings()
        .all()
    )
    result = []
    for row in rows:
        days = (row["expiration_date"] - reference).days
        if is_expired(row['expiration_date'], reference):
            result.append(
                {
                    **dict(row),
                    "days_remaining": days,
                    "alert_type": "expired",
                    "evaluation_date": reference,
                    "explanation": "unidad vencida; requiere descarte",
                }
            )
        elif days <= EXPIRY_WINDOWS[row["component"]]:
            result.append(
                {
                    **dict(row),
                    "days_remaining": days,
                    "alert_type": "expiry",
                    "evaluation_date": reference,
                    "explanation": f"vence dentro del umbral de {EXPIRY_WINDOWS[row['component']]} día(s)",
                }
            )
    return sorted(result, key=lambda x: (x["days_remaining"], x["expiration_date"], x["unit_id"]))


def stock_alerts(session: Session, reference: date, institution_code: str | None = None) -> list[dict]:
    rows = (
        session.execute(
            text("""SELECT blood_group,COUNT(*) AS stock FROM blood_units
        WHERE component='globulos_rojos' AND state='disponible' AND expiration_date > :ref
        AND (CAST(:institution AS text) IS NULL OR owner_institution_id=(SELECT id FROM institutions WHERE code=:institution))
        GROUP BY blood_group ORDER BY blood_group"""),
            {"ref": reference, "institution": institution_code},
        )
        .mappings()
        .all()
    )
    stock = {r['blood_group']: int(r['stock']) for r in rows}
    result = []
    for group in GROUPS:
        policy = resolve_threshold(session, institution_code, group)
        minimum = policy['effective_threshold']
        available = stock.get(group, 0)
        if minimum is not None and available < minimum:
            result.append({**policy, 'minimum_stock': minimum, 'stock': available,
                           'deficit': minimum-available, 'evaluation_date': reference,
                           'explanation': f'stock disponible {available} bajo umbral {minimum}'})
    return result


def eligible_donors(session: Session, group: str, reference: date) -> list[dict]:
    rows = (
        session.execute(
            text(
                "SELECT donor_id,blood_group,last_donation_date,deferred FROM donors WHERE blood_group=:group AND deferred=false"
            ),
            {"group": group},
        )
        .mappings()
        .all()
    )
    result = []
    for row in rows:
        days = (reference - row["last_donation_date"]).days
        if days >= 90:
            result.append(
                {
                    "donor_id": row["donor_id"],
                    "blood_group": row["blood_group"],
                    "last_donation_date": row["last_donation_date"],
                    "days_elapsed": days,
                    "eligible": True,
                    "reason": "han transcurrido al menos 90 días y no está diferido",
                }
            )
    return sorted(result, key=lambda x: (-x["days_elapsed"], x["donor_id"]))
