"""Generador estándar reproducible de inventario RBC ficticio y trazas FEFO."""
import argparse
import csv
import hashlib
import json
import math
import random
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

GROUPS = ("O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-")
# Supuestos arbitrarios de simulación, no frecuencias epidemiológicas.
WEIGHTS = (.34, .09, .29, .07, .11, .03, .05, .02)
INSTITUTIONS = tuple(f"SYN-HOSP-{i:02d}" for i in range(1, 6))
SIZES = (18, 29, 43, 62, 85)
QUANTITIES = (
    "opening_stock", "units_received", "units_requested", "units_fulfilled",
    "units_expired", "units_unfulfilled", "closing_stock", "safety_stock",
)
FIELDS = ("date", "institution_code", "blood_group", "component", *QUANTITIES)
VERSION = "synthetic-rbc-v1"


@dataclass(frozen=True)
class Config:
    seed: int = 42
    start: date = date(2025, 1, 1)
    days: int = 365

    def __post_init__(self):
        if type(self.seed) is not int or not 0 <= self.seed < 2**64:
            raise ValueError("seed must be an integer in [0, 2**64)")
        if type(self.start) is not date or type(self.days) is not int:
            raise ValueError("start must be a date and days an integer")
        if not 1 <= self.days <= 3660:
            raise ValueError("days must be in [1, 3660]")
        try:
            self.start - timedelta(days=41)
            self.start + timedelta(days=self.days + 42)
        except OverflowError:
            raise ValueError("date horizon out of range") from None


def _poisson(rng, mean):
    limit, product, count = math.exp(-mean), 1.0, 0
    while product > limit:
        product *= rng.random()
        count += 1
    return count - 1


def _lots(stock):
    return [[extraction.isoformat(), count] for extraction, count in sorted(stock.items()) if count]


def generate(config=Config()):
    """Demanda solicitada primero; consumo FEFO limitado por stock vigente."""
    rng = random.Random(config.seed)
    rows, traces = [], []
    stocks = {}
    safety = {}
    for institution, size in zip(INSTITUTIONS, SIZES, strict=True):
        for group, weight in zip(GROUPS, WEIGHTS, strict=True):
            key = institution, group
            safety[key] = max(1, round(size * weight * 2))
            stocks[key] = defaultdict(int)
            for _ in range(safety[key] * 2):
                stocks[key][config.start - timedelta(days=rng.randrange(42))] += 1
    for offset in range(config.days):
        day = config.start + timedelta(days=offset)
        for index, institution in enumerate(INSTITUTIONS):
            # Un shock compartido por hospital/día, independiente entre hospitales.
            shock = rng.uniform(1.8, 3.2) if rng.random() < .025 else 1.0
            seasonal = 1 + .18 * math.sin(2 * math.pi * (day.timetuple().tm_yday + index * 17) / 365)
            weekday = (1.12, 1.08, 1.03, 1.07, 1.0, .76, .69)[day.weekday()]
            for group, weight in zip(GROUPS, WEIGHTS, strict=True):
                key = institution, group
                stock = stocks[key]
                opening = sum(stock.values())
                trace = {"date": day.isoformat(), "institution_code": institution,
                         "blood_group": group, "opening": _lots(stock)}
                expired = {d: stock.pop(d) for d in list(stock) if d + timedelta(days=42) <= day}
                mean = SIZES[index] * weight
                requested = _poisson(rng, mean * seasonal * weekday * shock * rng.uniform(.7, 1.3))
                # Reposición irregular (donaciones/adquisiciones agregadas), no entradas reales.
                received = defaultdict(int)
                if rng.random() > .17:
                    replenishment = _poisson(rng, mean * rng.uniform(.65, 1.45))
                    if sum(stock.values()) < safety[key]:
                        replenishment += rng.randrange(safety[key] + 1)
                    extraction = day - timedelta(days=rng.randrange(15))
                    received[extraction] += replenishment
                    stock[extraction] += replenishment
                remaining, fulfilled_lots = requested, {}
                for extraction in sorted(stock):
                    used = min(stock[extraction], remaining)
                    if used:
                        fulfilled_lots[extraction] = used
                        stock[extraction] -= used
                        remaining -= used
                row = dict(zip(FIELDS[:4], (day.isoformat(), institution, group, "RBC")))
                row.update(zip(QUANTITIES, (
                    opening, sum(received.values()), requested, requested - remaining,
                    sum(expired.values()), remaining, sum(stock.values()), safety[key],
                )))
                trace.update(received=_lots(received), expired=_lots(expired),
                             fulfilled=_lots(fulfilled_lots), closing=_lots(stock))
                rows.append(row)
                traces.append(trace)
    return rows, traces


def validate(rows, traces, config=Config()):
    """Recalcula balances, continuidad, caducidad y FEFO desde lotes, sin RNG."""
    expected = config.days * len(INSTITUTIONS) * len(GROUPS)
    if len(rows) != expected or len(traces) != expected:
        raise ValueError("Unexpected row or trace count")
    seen, previous, lots_previous = set(), {}, {}

    def unpack(values):
        result = {}
        for extraction, amount in values:
            d = date.fromisoformat(extraction)
            if d in result or type(amount) is not int or amount <= 0:
                raise ValueError("Invalid batch quantity or duplicate extraction")
            result[d] = amount
        return result

    for row, trace in zip(rows, traces, strict=True):
        day = date.fromisoformat(row["date"])
        key = row["institution_code"], row["blood_group"]
        identity = day, *key
        if (identity in seen or key[0] not in INSTITUTIONS or key[1] not in GROUPS
                or not config.start <= day < config.start + timedelta(days=config.days)
                or row["component"] != "RBC"):
            raise ValueError("Invalid identity, component, date or duplicate row")
        seen.add(identity)
        if any(type(row[q]) is not int or row[q] < 0 for q in QUANTITIES):
            raise ValueError("Quantities must be nonnegative integers")
        if row["units_requested"] != row["units_fulfilled"] + row["units_unfulfilled"]:
            raise ValueError("Demand balance mismatch")
        if row["closing_stock"] != (row["opening_stock"] + row["units_received"]
                                    - row["units_fulfilled"] - row["units_expired"]):
            raise ValueError("Stock balance mismatch")
        if key in previous:
            previous_day, closing = previous[key]
            if day != previous_day + timedelta(days=1) or row["opening_stock"] != closing:
                raise ValueError("Daily continuity mismatch")
        elif day != config.start:
            raise ValueError("Missing first date")
        if any(trace[k] != row[k] for k in ("date", "institution_code", "blood_group")):
            raise ValueError("Trace identity mismatch")
        opening, received, expired, used, closing = (
            unpack(trace[name]) for name in ("opening", "received", "expired", "fulfilled", "closing")
        )
        if key in lots_previous and opening != lots_previous[key]:
            raise ValueError("Batch continuity mismatch")
        if any(d > day or d + timedelta(days=42) < day for d in opening):
            raise ValueError("Invalid opening batch age")
        required_expiry = {d: n for d, n in opening.items() if d + timedelta(days=42) <= day}
        if expired != required_expiry:
            raise ValueError("Expiry policy mismatch")
        available = {d: n for d, n in opening.items() if d not in expired}
        for d, n in received.items():
            if not d <= day < d + timedelta(days=42):
                raise ValueError("Received expired or future batch")
            available[d] = available.get(d, 0) + n
        remaining, expected_used = row["units_requested"], {}
        for d in sorted(available):
            n = min(available[d], remaining)
            if n:
                expected_used[d] = n
                available[d] -= n
                remaining -= n
        available = {d: n for d, n in available.items() if n}
        if used != expected_used or closing != available:
            raise ValueError("FEFO or closing batches mismatch")
        for name, batches in (("opening_stock", opening), ("units_received", received),
                              ("units_expired", expired), ("units_fulfilled", used),
                              ("closing_stock", closing)):
            if row[name] != sum(batches.values()):
                raise ValueError("Trace total mismatch")
        previous[key] = day, row["closing_stock"]
        lots_previous[key] = closing
    return {"records": len(rows), "series": len(previous), "batch_validation": "PASS"}


def summarize(rows):
    groups = {}
    for row in rows:
        key = row["institution_code"], row["blood_group"]
        if key not in groups:
            groups[key] = {"institution_code": key[0], "blood_group": key[1], "days": 0,
                           **{q: 0 for q in QUANTITIES}, "min_requested": row["units_requested"],
                           "max_requested": 0, "first_opening_stock": row["opening_stock"]}
        g = groups[key]
        g["days"] += 1
        for q in QUANTITIES:
            g[q] += row[q]
        g["min_requested"] = min(g["min_requested"], row["units_requested"])
        g["max_requested"] = max(g["max_requested"], row["units_requested"])
        g["last_closing_stock"] = row["closing_stock"]
    for g in groups.values():
        g["mean_requested"] = g["units_requested"] / g["days"]
        g["mean_closing_stock"] = g["closing_stock"] / g["days"]
    totals = {q: sum(r[q] for r in rows) for q in QUANTITIES}
    totals["initial_stock"] = sum(g["first_opening_stock"] for g in groups.values())
    totals["final_stock"] = sum(g["last_closing_stock"] for g in groups.values())
    return {"totals": totals, "by_institution_and_group": list(groups.values())}


def write_dataset(config=Config(), output=Path("data/synthetic/gate5b1")):
    # Ningún destino fuera del árbol sintético, incluso mediante enlaces/junctions.
    root = Path(__file__).resolve().parents[2] / "data" / "synthetic"
    output = Path(output).resolve()
    if not output.is_relative_to(root.resolve()) or output == root.resolve():
        raise ValueError("Output must be a dedicated directory inside data/synthetic")
    rows, traces = generate(config)
    validation = validate(rows, traces, config)
    output.mkdir(parents=True, exist_ok=True)
    paths = [output / name for name in ("daily.csv", "batches.jsonl", "summary.json", "metadata.json")]
    if any(p.exists() for p in paths):
        raise ValueError("Output artifacts already exist; choose a new directory")
    with paths[0].open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    with paths[1].open("w", encoding="utf-8", newline="\n") as stream:
        for trace in traces:
            stream.write(json.dumps(trace, sort_keys=True, separators=(",", ":")) + "\n")
    summary = summarize(rows)
    paths[2].write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    metadata = {"policy_version": VERSION, "config": {**asdict(config), "start": config.start.isoformat()},
                "end": (config.start + timedelta(days=config.days - 1)).isoformat(),
                "fictional_institutions": list(INSTITUTIONS), "component": "RBC",
                "validation": validation, "rng": "Python random.Random / MT19937; Python 3.13",
                "rbc_lifetime_days": 42, "created_by": "reproducible simulation, not clinical data",
                "sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths[:3]}}
    paths[3].write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return metadata, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2025, 1, 1))
    parser.add_argument("--days", type=int, default=365)
    parser.add_argument("--output", type=Path, default=Path("data/synthetic/gate5b1"))
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    try:
        if args.validate_only:
            metadata, summary = validate_artifacts(args.output)
        else:
            metadata, summary = write_dataset(Config(args.seed, args.start, args.days), args.output)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps({"metadata": metadata, "totals": summary["totals"]}, indent=2))


def validate_artifacts(output):
    output = Path(output)
    metadata = json.loads((output / "metadata.json").read_text(encoding="utf-8"))
    for name in ("daily.csv", "batches.jsonl", "summary.json"):
        if hashlib.sha256((output / name).read_bytes()).hexdigest() != metadata["sha256"][name]:
            raise ValueError("Artifact hash mismatch")
    with (output / "daily.csv").open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames) != FIELDS:
            raise ValueError("CSV contract mismatch")
        rows = [{k: int(v) if k in QUANTITIES else v for k, v in row.items()} for row in reader]
    traces = [json.loads(line) for line in (output / "batches.jsonl").read_text().splitlines()]
    c = metadata["config"]
    config = Config(c["seed"], date.fromisoformat(c["start"]), c["days"])
    validation = validate(rows, traces, config)
    summary = summarize(rows)
    if (validation != metadata["validation"]
            or summary != json.loads((output / "summary.json").read_text(encoding="utf-8"))):
        raise ValueError("Metadata or summary mismatch")
    return metadata, summary


if __name__ == "__main__":
    main()
