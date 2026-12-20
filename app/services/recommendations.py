import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.services.thresholds import resolve_threshold
from app.domain.rules import GROUPS, LIFE_DAYS
from app.schemas import ReservationRequest
from app.services.core import fingerprint
from pydantic import ValidationError


def read_deduplicated_demand(path):
    requests = []
    seen = {}
    stats = {'duplicate_retries': 0, 'conflicting_retries': 0, 'invalid_observations': 0}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        try:
            item = json.loads(line)
            request = ReservationRequest(
                request_id=item['request_id'], requesting_institution_code=str(item['establecimiento_deis']),
                patient_id=item['paciente_id'], identifier_type=item['tipo_identificador'],
                recipient_group=item['receptor_grupo'], component=item['componente'], quantity=item['cantidad'])
            if (not request.request_id or not request.patient_id or not request.requesting_institution_code
                    or request.recipient_group not in GROUPS or request.component not in LIFE_DAYS
                    or type(item['cantidad']) is not int):
                raise ValueError('contenido funcional invalido')
        except (KeyError, TypeError, ValueError, ValidationError):
            stats['invalid_observations'] += 1
            continue
        functional = fingerprint(request)
        if request.request_id in seen:
            stats['duplicate_retries' if seen[request.request_id] == functional else 'conflicting_retries'] += 1
            continue
        seen[request.request_id] = functional
        requests.append(request)
    return requests, stats


def weekly_recommendations(session: Session, reference: date, official_root: Path, institution_code: str | None = None) -> list[dict]:
    base = official_root / "02_banco_sangre"
    horizon_end = reference + timedelta(days=7)
    requests, stats = read_deduplicated_demand(base / 'solicitudes.jsonl')
    requests = [item for item in requests if institution_code is None or item.requesting_institution_code == institution_code]
    demand = Counter()
    for item in requests:
        if item.component == 'globulos_rojos':
            demand[item.recipient_group] += item.quantity
    rows = (
        session.execute(
            text("""SELECT g.blood_group,COALESCE(COUNT(u.id),0) AS inventory FROM
        (SELECT unnest(ARRAY['O-','O+','A-','A+','B-','B+','AB-','AB+']) AS blood_group) g
        LEFT JOIN blood_units u ON u.blood_group=g.blood_group::blood_group AND u.component='globulos_rojos' AND u.state='disponible' AND u.expiration_date > :horizon_end
        AND (CAST(:institution AS text) IS NULL OR u.owner_institution_id=(SELECT id FROM institutions WHERE code=:institution))
        GROUP BY g.blood_group ORDER BY g.blood_group"""),
            {"horizon_end": horizon_end, "institution": institution_code},
        )
        .mappings()
        .all()
    )
    result = []
    for row in rows:
        projected = demand[row["blood_group"]] * 7
        inventory = int(row["inventory"])
        policy = resolve_threshold(session, institution_code, row['blood_group'])
        safety = policy['effective_threshold']
        recommended = max(0, projected + safety - inventory) if safety is not None else None
        result.append(
            {
                "blood_group": row["blood_group"],
                "component": "globulos_rojos",
                "method": "baseline_deduplicated_daily_units_x7",
                "policy_version": "2.0",
                "evaluation_date": reference,
                "horizon_days": 7,
                "horizon_end": horizon_end,
                "observations": len(requests),
                "requested_units_observed": demand[row['blood_group']],
                **stats,
                "demand_projected": projected,
                "inventory_utilizable": inventory,
                "stock_safety": safety,
                "threshold_source": policy['threshold_source'],
                "configuration_incomplete": not policy['configured'],
                "confirmed_incoming": 0,
                "projected_deficit": recommended,
                "recommended_units": recommended,
                "explanation": "estimación conservadora con solicitudes oficiales deduplicadas; no es predicción estadística validada",
                "limitations": "historial oficial de una sola fecha y sin entradas confirmadas",
            }
        )
    return result
