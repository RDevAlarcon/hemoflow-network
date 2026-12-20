"""Contrato congelado de inferencia: no importa NumPy, Joblib ni persistencia."""
import math

MODEL_ID = "moving_28"
HISTORY_DAYS = 28
HORIZON_DAYS = 7
DATASET_SHA256 = "efd17bfdb3d97ede0e466dc62553e59fad68e20b7f57b7dee8448bfb7d4accb3"


def weekly_from_mean(mean):
    value = float(mean)
    if not math.isfinite(value):
        raise ValueError("Nonfinite historical mean")
    return max(0., HORIZON_DAYS * value)


def baseline_predictions(means):
    return [weekly_from_mean(mean) for mean in means]
