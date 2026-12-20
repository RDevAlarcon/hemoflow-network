import csv
import json
from datetime import date
from pathlib import Path
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.domain.rules import expiration_date
from app.domain.rules import GROUPS, STATES, LIFE_DAYS


def validate_unit_row(row: dict) -> None:
    required = {"unidad_id", "grupo", "componente", "fecha_extraccion", "estado"}
    missing = required - row.keys()
    if missing:
        raise ValueError(f"campos faltantes: {sorted(missing)}")
    if not row["unidad_id"]:
        raise ValueError("unidad_id vacío")
    if row["grupo"] not in GROUPS:
        raise ValueError(f"grupo desconocido: {row['grupo']}")
    if row["componente"] not in LIFE_DAYS:
        raise ValueError(f"componente desconocido: {row['componente']}")
    if row["estado"] not in STATES:
        raise ValueError(f"estado desconocido: {row['estado']}")
    try:
        date.fromisoformat(row["fecha_extraccion"])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"fecha inválida: {row['fecha_extraccion']}") from exc


def import_official(session: Session, root: Path) -> dict:
    base = root / "02_banco_sangre"
    received = imported = duplicates = 0
    establishment = next(csv.DictReader((base / "establecimientos.csv").open(encoding="utf-8-sig")))
    session.execute(
        text(
            "INSERT INTO institutions(code,name,region_code,commune_code,health_service_code) VALUES (:code,:name,:region,:commune,:service) ON CONFLICT (code) DO NOTHING"
        ),
        {
            "code": establishment["codigo_deis"],
            "name": establishment["nombre"],
            "region": establishment["region_codigo"],
            "commune": establishment["comuna_codigo"],
            "service": establishment["servicio_salud_codigo"],
        },
    )
    inst = session.execute(
        text("SELECT id FROM institutions WHERE code=:code"), {"code": establishment["codigo_deis"]}
    ).scalar()
    with (base / "unidades.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            received += 1
            validate_unit_row(row)
            exists = session.execute(
                text("SELECT 1 FROM blood_units WHERE unit_id=:id"), {"id": row["unidad_id"]}
            ).scalar()
            if exists:
                duplicates += 1
                continue
            session.execute(
                text(
                    "INSERT INTO blood_units(unit_id,owner_institution_id,blood_group,component,extraction_date,expiration_date,state,reservation_date_known) VALUES (:id,:inst,:group,:component,:extract,:expire,:state,:known)"
                ),
                {
                    "id": row["unidad_id"],
                    "inst": inst,
                    "group": row["grupo"],
                    "component": row["componente"],
                    "extract": date.fromisoformat(row["fecha_extraccion"]),
                    "expire": expiration_date(
                        date.fromisoformat(row["fecha_extraccion"]), row["componente"]
                    ),
                    "state": row["estado"],
                    "known": row["estado"] != "reservada",
                },
            )
            imported += 1
    donor_received = donor_imported = donor_duplicates = 0
    with (base / "donantes.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            donor_received += 1
            exists = session.execute(
                text("SELECT 1 FROM donors WHERE donor_id=:id"), {"id": row["donante_id"]}
            ).scalar()
            if exists:
                donor_duplicates += 1
                continue
            session.execute(
                text(
                    "INSERT INTO donors(donor_id,blood_group,last_donation_date,deferred) VALUES (:id,:group,:last,:deferred)"
                ),
                {
                    "id": row["donante_id"],
                    "group": row["grupo"],
                    "last": date.fromisoformat(row["fecha_ultima_donacion"]),
                    "deferred": row["diferido"] == "si",
                },
            )
            donor_imported += 1
    threshold_data = json.loads((base / "umbrales.json").read_text(encoding="utf-8-sig"))
    threshold_imported = 0
    for group, minimum in threshold_data["umbral_stock_disponible_por_grupo"].items():
        session.execute(
            text(
                "INSERT INTO thresholds(component,blood_group,minimum_stock) VALUES ('globulos_rojos',:group,:minimum) ON CONFLICT (component,blood_group) DO UPDATE SET minimum_stock=excluded.minimum_stock"
            ),
            {"group": group, "minimum": minimum},
        )
        threshold_imported += 1
    catalog_imported = 0
    for path in (base / "codigos_n231").glob("*.csv"):
        catalog = path.stem
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.reader(f, delimiter=";"):
                if len(row) != 2 or row[0] == "Código":
                    continue
                session.execute(
                    text(
                        "INSERT INTO catalog_entries(catalog,code,label) VALUES (:catalog,:code,:label) ON CONFLICT (catalog,code) DO UPDATE SET label=excluded.label"
                    ),
                    {"catalog": catalog, "code": row[0], "label": row[1]},
                )
                catalog_imported += 1
    request_count = sum(
        1 for line in (base / "solicitudes.jsonl").open(encoding="utf-8-sig") if line.strip()
    )
    session.commit()
    return {
        "units": {
            "received": received,
            "imported": imported,
            "duplicates": duplicates,
            "rejected": 0,
        },
        "donors": {
            "received": donor_received,
            "imported": donor_imported,
            "duplicates": donor_duplicates,
        },
        "establishments": 1,
        "thresholds": threshold_imported,
        "catalog_entries": catalog_imported,
        "requests_available": request_count,
        "requests_executed": 0,
    }
