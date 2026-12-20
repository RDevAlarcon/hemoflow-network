from datetime import date, timedelta

LIFE_DAYS = {"globulos_rojos": 42, "plaquetas": 5, "plasma": 365}
GROUPS = ("O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+")
STATES = ("disponible", "reservada", "transfundida", "descartada")
TRANSITIONS = {
    ("disponible", "reservada"),
    ("reservada", "transfundida"),
    ("disponible", "descartada"),
    ("reservada", "descartada"),
    ("reservada", "disponible"),
}


def expiration_date(extraction_date: date, component: str) -> date:
    try:
        days = LIFE_DAYS[component]
    except KeyError as exc:
        raise ValueError(f"componente no soportado: {component}") from exc
    return extraction_date + timedelta(days=days)


def is_expired(expiration: date, reference: date) -> bool:
    return reference >= expiration


def compatible(donor: str, recipient: str, component: str) -> bool:
    if component != "globulos_rojos" or donor not in GROUPS or recipient not in GROUPS:
        return False
    abo_d, rh_d = donor.rstrip("+-"), donor[-1]
    abo_r, rh_r = recipient.rstrip("+-"), recipient[-1]
    abo_ok = abo_d == abo_r or abo_d == "O" or abo_r == "AB"
    rh_ok = rh_r == "+" or rh_d == "-"
    return abo_ok and rh_ok


def priority(donor: str, recipient: str) -> int:
    if donor == recipient:
        return 0
    if donor == "O-":
        return 2
    return 1


def transition(current: str, target: str) -> None:
    if (current, target) not in TRANSITIONS:
        raise ValueError(f"transición no permitida: {current} -> {target}")
