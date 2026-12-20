from datetime import date
import pytest
from app.domain.rules import compatible, expiration_date, is_expired, transition


def test_expiration_rules():
    assert expiration_date(date(2026, 11, 5), "globulos_rojos") == date(2026, 12, 17)
    assert expiration_date(date(2026, 12, 12), "plaquetas") == date(2026, 12, 17)
    assert is_expired(date(2026, 12, 16), date(2026, 12, 16))


def test_64_abo_rh_combinations():
    groups = ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"]
    assert all(isinstance(compatible(d, r, "globulos_rojos"), bool) for d in groups for r in groups)
    assert compatible("O-", "AB+", "globulos_rojos") and not compatible(
        "O+", "A-", "globulos_rojos"
    )
    assert not compatible("O-", "A+", "plaquetas")


def test_state_machine():
    transition("disponible", "reservada")
    with pytest.raises(ValueError):
        transition("transfundida", "disponible")
