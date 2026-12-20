"""Métricas y regla de selección predefinida; no recibe datos del test."""
import numpy as np


def nonnegative(predictions):
    values = np.asarray(predictions, dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("Nonfinite predictions")
    return np.maximum(0, values)


def metrics(actual, predicted):
    actual, predicted = np.asarray(actual, dtype=float), nonnegative(predicted)
    if (actual.shape != predicted.shape or not actual.size
            or not np.isfinite(actual).all() or (actual < 0).any()):
        raise ValueError("Invalid metric input")
    error = predicted - actual
    denominator = actual.sum()
    return {"mae": float(np.abs(error).mean()), "rmse": float(np.sqrt((error**2).mean())),
            "wape": float(np.abs(error).sum() / denominator) if denominator else None,
            "bias": float(error.mean())}  # Positivo = sobreestimación.


def choose_model(results):
    baseline = min((r for r in results if r["name"].startswith("moving_")),
                   key=lambda r: (r["mean_mae"], r["name"]))
    learned = min((r for r in results if not r["name"].startswith("moving_")),
                  key=lambda r: (r["mean_mae"], r["name"]))
    # Mejora consistente predefinida: >=2% media y ganador en >=4/5 folds.
    wins = sum(a < b for a, b in zip(learned["fold_mae"], baseline["fold_mae"], strict=True))
    improvement = 1 - learned["mean_mae"] / baseline["mean_mae"] if baseline["mean_mae"] else 0
    selected = learned if improvement >= .02 and wins >= 4 else baseline
    return {"selected": selected["name"], "baseline": baseline["name"],
            "best_learned": learned["name"], "learned_improvement_fraction": improvement,
            "learned_fold_wins": wins, "rule": "at least 2% lower MAE and 4/5 fold wins"}
