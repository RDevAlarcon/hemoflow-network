import json
import csv
from datetime import date
from pathlib import Path
from app.domain.rules import expiration_date

BASE = Path("data/official/02_banco_sangre")


def test_ca4_official_dates_and_alert_windows():
    examples = json.loads((BASE / "ejemplos_aceptacion.json").read_text(encoding="utf-8-sig"))
    assert expiration_date(
        date.fromisoformat(examples["CA4"]["glóbulos_rojos_extraidos"]), "globulos_rojos"
    ) == date.fromisoformat(examples["CA4"]["esperado_vence"])
    assert expiration_date(
        date.fromisoformat(examples["CA4"]["plaquetas_extraidas"]), "plaquetas"
    ) == date.fromisoformat(examples["CA4"]["plaquetas_esperado_vence"])


def test_ca7_official_donors():
    rows = list(csv.DictReader((BASE / "donantes.csv").open(encoding="utf-8-sig")))
    by = {r["donante_id"]: r for r in rows}
    ref = date(2026, 12, 16)
    assert (ref - date.fromisoformat(by["D-10"]["fecha_ultima_donacion"])).days >= 90 and by[
        "D-10"
    ]["diferido"] == "no"
    assert (ref - date.fromisoformat(by["D-11"]["fecha_ultima_donacion"])).days < 90 and by["D-11"][
        "diferido"
    ] == "no"
