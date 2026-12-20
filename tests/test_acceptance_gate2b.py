from datetime import date
import pytest
from app.domain.rules import compatible, expiration_date, priority


def test_ca1_vencimiento_determinista():
    units = [("U-101", date(2026, 12, 20)), ("U-102", date(2026, 12, 18))]
    assert sorted(units, key=lambda x: (priority("O+", "O+"), x[1], x[0]))[0][0] == "U-102"


def test_ca2_protege_o_negativo():
    units = [
        ("U-301", "A-", date(2026, 12, 25)),
        ("U-302", "O+", date(2026, 12, 20)),
        ("U-303", "O-", date(2026, 12, 22)),
    ]
    ordered = sorted(units, key=lambda x: (priority(x[1], "A+"), x[2], x[0]))
    assert ordered[0][0] == "U-302"
    assert ordered[-1][0] == "U-303"


def test_ca3_incompatibilidad():
    assert not compatible("O+", "A-", "globulos_rojos")
    assert not compatible("A+", "A-", "globulos_rojos")


def test_ca4_fechas_exactas():
    assert expiration_date(date(2026, 11, 5), "globulos_rojos") == date(2026, 12, 17)
    assert expiration_date(date(2026, 12, 12), "plaquetas") == date(2026, 12, 17)


DONORS_BY_RECIPIENT = {
    "O-": {"O-"},
    "O+": {"O-", "O+"},
    "A-": {"O-", "A-"},
    "A+": {"O-", "O+", "A-", "A+"},
    "B-": {"O-", "B-"},
    "B+": {"O-", "O+", "B-", "B+"},
    "AB-": {"O-", "A-", "B-", "AB-"},
    "AB+": {"O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"},
}


@pytest.mark.parametrize(
    "donor,recipient",
    [
        (d, r)
        for r in DONORS_BY_RECIPIENT
        for d in ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"]
    ],
)
def test_compatibilidad_64_combinaciones(donor, recipient):
    # La expectativa se declara en la matriz independiente, no se obtiene de compatible().
    assert compatible(donor, recipient, "globulos_rojos") is (
        donor in DONORS_BY_RECIPIENT[recipient]
    )


@pytest.mark.parametrize("component", ["plaquetas", "plasma"])
def test_componentes_fuera_de_compatibilidad(component):
    assert not compatible("O-", "AB+", component)
