"""View model: agregación de consultas y servicios existentes, sin reglas JS."""
from collections import Counter
from datetime import date

from sqlalchemy import text

from app.domain.rules import GROUPS, is_expired
from app.services.alerts import eligible_donors, expiry_alerts, stock_alerts
from app.services.thresholds import InstitutionNotFound, resolve_threshold

REFERENCE = date(2026, 12, 16)
COMPONENTS = {"globulos_rojos": "Glóbulos rojos", "plaquetas": "Plaquetas", "plasma": "Plasma"}


def executive_summary(db, institution_code=None):
    institutions = [dict(row) for row in db.execute(text(
        "SELECT code,name FROM institutions ORDER BY name,code")).mappings()]
    if institution_code is not None and institution_code not in {r["code"] for r in institutions}:
        raise InstitutionNotFound("establecimiento inexistente")
    selected = institution_code or (institutions[0]["code"] if institutions else None)
    units = [dict(row) for row in db.execute(text("""
        SELECT unit_id,blood_group,component,state,expiration_date FROM blood_units
        WHERE (CAST(:code AS text) IS NULL OR owner_institution_id=
            (SELECT id FROM institutions WHERE code=:code)) ORDER BY unit_id
        """), {"code": selected}).mappings()]
    available = [r for r in units if r["state"] == "disponible"
                 and not is_expired(r["expiration_date"], REFERENCE)]
    stocks = Counter(r["blood_group"] for r in available if r["component"] == "globulos_rojos")
    cards = []
    for group in GROUPS:
        policy = resolve_threshold(db, selected, group)
        threshold, stock = policy["effective_threshold"], stocks[group]
        deficit = max(0, threshold - stock) if threshold is not None else None
        state, label = ("unconfigured", "Sin umbral configurado") if threshold is None else (
            ("critical", "Sin stock") if stock == 0 else (
                ("warning", "Bajo umbral") if deficit else ("ok", "Stock suficiente")))
        cards.append({**policy, "stock": stock, "deficit": deficit, "status": state, "label": label})
    ids = {u["unit_id"] for u in units}
    expiring = [r for r in expiry_alerts(db, REFERENCE) if r["unit_id"] in ids]
    low = stock_alerts(db, REFERENCE, selected)
    priority = [{"title": f"{'Sin stock' if r['stock'] == 0 else 'Stock bajo'} · {r['blood_group']}",
                 "description": f"{r['stock']} disponibles · mínimo {r['minimum_stock']} · déficit {r['deficit']}",
                 "level": "critical" if r["stock"] == 0 else "warning"} for r in low]
    for item in expiring:
        expired = item["alert_type"] == "expired"
        priority.append({"title": ("Vencida · requiere descarte" if expired else "Próximo vencimiento")
                         + " · " + item["blood_group"],
                         "description": f"{COMPONENTS[item['component']]} · {item['state']} · "
                         f"vencimiento {item['expiration_date'].strftime('%d-%m-%Y')}",
                         "level": "critical" if expired else "warning"})
    priority.sort(key=lambda r: r["level"] != "critical")
    components = Counter(r["component"] for r in units)
    return {
        "institutions": institutions, "selected": selected,
        "institution_name": next((r["name"] for r in institutions if r["code"] == selected),
                                 "Sin establecimientos registrados"),
        "reference": REFERENCE, "total": len(units), "available": len(available),
        "reserved": sum(r["state"] == "reservada" for r in units), "low_groups": len(low),
        "expiring": sum(r["alert_type"] == "expiry" for r in expiring),
        "eligible": sum(len(eligible_donors(db, g, REFERENCE)) for g in GROUPS),
        "cards": cards, "priority": priority, "priority_total": len(priority),
        "components": [{"code": c, "label": label, "count": components[c]}
                       for c, label in COMPONENTS.items()],
    }
