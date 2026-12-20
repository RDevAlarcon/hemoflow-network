import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from sqlalchemy import text
from sqlalchemy.orm import Session


def weekly_recommendations(session: Session, reference: date, official_root: Path) -> list[dict]:
    base = official_root / "02_banco_sangre"
    horizon_end = reference + timedelta(days=7)
    requests = []
    seen = set()
    for line in (base / "solicitudes.jsonl").open(encoding="utf-8-sig"):
        item = json.loads(line)
        functional = tuple(
            item[k]
            for k in (
                "request_id",
                "establecimiento_deis",
                "paciente_id",
                "tipo_identificador",
                "receptor_grupo",
                "componente",
                "cantidad",
            )
        )
        if functional not in seen:
            seen.add(functional)
            requests.append(item)
    demand = Counter(
        item["receptor_grupo"] for item in requests if item["componente"] == "globulos_rojos"
    )
    rows = (
        session.execute(
            text("""SELECT g.blood_group,COALESCE(COUNT(u.id),0) AS inventory,t.minimum_stock FROM
        (SELECT unnest(ARRAY['O-','O+','A-','A+','B-','B+','AB-','AB+']) AS blood_group) g
        LEFT JOIN blood_units u ON u.blood_group=g.blood_group::blood_group AND u.component='globulos_rojos' AND u.state='disponible' AND u.expiration_date > :horizon_end
        LEFT JOIN thresholds t ON t.blood_group=g.blood_group::blood_group AND t.component='globulos_rojos'
        GROUP BY g.blood_group,t.minimum_stock ORDER BY g.blood_group"""),
            {"horizon_end": horizon_end},
        )
        .mappings()
        .all()
    )
    result = []
    for row in rows:
        projected = demand[row["blood_group"]] * 7
        inventory = int(row["inventory"])
        safety = int(row["minimum_stock"] or 0)
        recommended = max(0, projected + safety - inventory)
        result.append(
            {
                "blood_group": row["blood_group"],
                "component": "globulos_rojos",
                "method": "baseline_deduplicated_daily_requests_x7",
                "evaluation_date": reference,
                "horizon_days": 7,
                "horizon_end": horizon_end,
                "observations": len(requests),
                "demand_projected": projected,
                "inventory_utilizable": inventory,
                "stock_safety": safety,
                "confirmed_incoming": 0,
                "projected_deficit": recommended,
                "recommended_units": recommended,
                "explanation": "estimación conservadora con solicitudes oficiales deduplicadas; no es predicción estadística validada",
                "limitations": "historial oficial de una sola fecha y sin entradas confirmadas",
            }
        )
    return result
