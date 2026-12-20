import pytest
from app.domain.rules import TRANSITIONS, transition


@pytest.mark.parametrize("current,target", sorted(TRANSITIONS))
def test_transiciones_permitidas(current, target):
    transition(current, target)


@pytest.mark.parametrize(
    "current,target",
    [
        ("transfundida", "disponible"),
        ("transfundida", "reservada"),
        ("descartada", "disponible"),
        ("descartada", "reservada"),
        ("disponible", "transfundida"),
        ("disponible", "disponible"),
    ],
)
def test_transiciones_prohibidas(current, target):
    with pytest.raises(ValueError):
        transition(current, target)
