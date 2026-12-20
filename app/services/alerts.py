from datetime import date
from sqlalchemy import text
from sqlalchemy.orm import Session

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
        if days < 0:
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


def stock_alerts(session: Session, reference: date) -> list[dict]:
    rows = (
        session.execute(
            text("""SELECT t.blood_group,t.component,t.minimum_stock,COUNT(u.id) AS stock
        FROM thresholds t LEFT JOIN blood_units u ON u.blood_group=t.blood_group AND u.component=t.component
        AND u.state='disponible' AND u.expiration_date > :ref
        GROUP BY t.blood_group,t.component,t.minimum_stock ORDER BY t.blood_group"""),
            {"ref": reference},
        )
        .mappings()
        .all()
    )
    return [
        {
            **dict(r),
            "stock": int(r["stock"]),
            "deficit": max(0, int(r["minimum_stock"]) - int(r["stock"])),
            "evaluation_date": reference,
            "explanation": f"stock disponible {r['stock']} bajo umbral {r['minimum_stock']}",
        }
        for r in rows
        if int(r["stock"]) < int(r["minimum_stock"])
    ]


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
