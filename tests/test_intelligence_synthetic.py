"""Contrato sintético independiente de PostgreSQL y de los datos oficiales."""
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from app.intelligence.synthetic import (
    GROUPS, INSTITUTIONS, QUANTITIES, Config, generate, summarize, validate,
    validate_artifacts, write_dataset,
)


@pytest.fixture(scope="module")
def dataset():
    return generate(Config())


def test_exact_official_synthetic_contract(dataset):
    rows, traces = dataset
    assert len(rows) == 14600
    assert {r["institution_code"] for r in rows} == set(INSTITUTIONS)
    assert {r["blood_group"] for r in rows} == set(GROUPS)
    dates = {r["date"] for r in rows}
    assert len(dates) == 365
    assert min(dates) == "2025-01-01"
    assert max(dates) == "2025-12-31"
    assert len({(r["date"], r["institution_code"], r["blood_group"]) for r in rows}) == 14600
    assert {r["component"] for r in rows} == {"RBC"}
    assert validate(rows, traces)["batch_validation"] == "PASS"


def test_nonnegative_balances_and_continuity(dataset):
    rows, _ = dataset
    previous = {}
    for row in rows:
        assert all(type(row[q]) is int and row[q] >= 0 for q in QUANTITIES)
        assert row["units_requested"] == row["units_fulfilled"] + row["units_unfulfilled"]
        assert row["closing_stock"] == (row["opening_stock"] + row["units_received"]
                                        - row["units_expired"] - row["units_fulfilled"])
        key = row["institution_code"], row["blood_group"]
        if key in previous:
            assert row["opening_stock"] == previous[key]
        previous[key] = row["closing_stock"]
    totals = summarize(rows)["totals"]
    assert totals["initial_stock"] + totals["units_received"] == (
        totals["final_stock"] + totals["units_expired"] + totals["units_fulfilled"])


def test_expiry_and_fefo_independent_batch_replay(dataset):
    _, traces = dataset
    expired_events = 0
    for t in traces:
        day = date.fromisoformat(t["date"])
        stock = dict(t["opening"])
        expected_expired = {d: n for d, n in stock.items()
                            if date.fromisoformat(d) + timedelta(days=42) <= day}
        assert dict(t["expired"]) == expected_expired
        expired_events += len(expected_expired)
        for d in expected_expired:
            del stock[d]
        for d, n in t["received"]:
            stock[d] = stock.get(d, 0) + n
        for d, n in t["fulfilled"]:
            assert date.fromisoformat(d) + timedelta(days=42) > day
            assert d == min(k for k, v in stock.items() if v)
            assert 0 < n <= stock[d]
            stock[d] -= n
        assert dict(t["closing"]) == {d: n for d, n in stock.items() if n}
    assert expired_events > 0


def test_seed_42_reproduces_all_rows_and_batches(dataset):
    assert generate(Config(seed=42)) == dataset
    assert generate(Config(seed=43))[0] != dataset[0]


def test_institutions_have_variable_demand_and_realized_shortages(dataset):
    rows, _ = dataset
    totals = [sum(r["units_requested"] for r in rows if r["institution_code"] == i)
              for i in INSTITUTIONS]
    assert len(set(totals)) == 5
    assert totals == sorted(totals)
    assert len({r["units_requested"] for r in rows}) > 10
    assert sum(r["units_unfulfilled"] for r in rows) > 0
    assert sum(r["units_received"] for r in rows) > 0


@pytest.mark.parametrize("kwargs", [
    {"seed": -1}, {"seed": True}, {"seed": 1.5}, {"seed": 2**64},
    {"days": 0}, {"days": -1}, {"days": True}, {"days": 3661},
    {"start": "2025-01-01"}, {"start": date.min}, {"start": date.max},
])
def test_invalid_configurations_rejected(kwargs):
    with pytest.raises(ValueError):
        Config(**kwargs)


@pytest.mark.parametrize("destination", ["data/official/forbidden", "data/demo/forbidden", "."])
def test_output_cannot_target_official_or_backend_files(destination):
    with pytest.raises(ValueError, match="inside data/synthetic"):
        write_dataset(Config(days=1), destination)


def test_configurable_horizon_preserves_contract():
    config = Config(seed=7, start=date(2024, 2, 28), days=3)
    rows, traces = generate(config)
    assert len(rows) == 120
    assert {r["date"] for r in rows} == {"2024-02-28", "2024-02-29", "2024-03-01"}
    validate(rows, traces, config)


@pytest.mark.parametrize("defect", ["negative", "duplicate", "balance", "expiry", "fefo"])
def test_validator_rejects_corrupted_data(defect):
    config = Config(days=2)
    rows, traces = deepcopy(generate(config))
    if defect == "negative":
        rows[0]["safety_stock"] = -1
    elif defect == "duplicate":
        rows[1] = deepcopy(rows[0])
    elif defect == "balance":
        rows[0]["closing_stock"] += 1
    elif defect == "expiry":
        traces[0]["expired"] = [["2024-12-31", 1]]
    else:
        traces[0]["fulfilled"] = []
    with pytest.raises(ValueError):
        validate(rows, traces, config)


def test_artifact_roundtrip_reproducibility_and_tamper_detection():
    root = Path(__file__).resolve().parents[1] / "data" / "synthetic"
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="validation-", dir=root) as temporary:
        first, second = Path(temporary) / "first", Path(temporary) / "second"
        metadata, summary = write_dataset(Config(days=5), first)
        assert validate_artifacts(first) == (metadata, summary)
        write_dataset(Config(days=5), second)
        for name in ("daily.csv", "batches.jsonl", "summary.json", "metadata.json"):
            assert (first / name).read_bytes() == (second / name).read_bytes()
        original = (first / "daily.csv").read_bytes()
        with pytest.raises(ValueError, match="already exist"):
            write_dataset(Config(days=5), first)
        assert (first / "daily.csv").read_bytes() == original
        (second / "daily.csv").write_bytes(original + b"\n")
        with pytest.raises(ValueError, match="hash mismatch"):
            validate_artifacts(second)
