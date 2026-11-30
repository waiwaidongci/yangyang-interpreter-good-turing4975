"""Estimate frequency of rare dispatch codes and reserve mass for unknown codes."""
from collections import Counter
from math import exp, fsum, log, log1p, sqrt
from statistics import mean


def _key(row):
    return row["language"], row["office"]


def _frequency_weights(spectrum):
    frequencies = sorted(spectrum)
    if len(frequencies) < 3:
        raise ValueError("Smoothing requires at least three occupied frequency classes.")
    x, y = [], []
    for index, frequency in enumerate(frequencies):
        below = frequencies[index - 1] if index else 0
        above = frequencies[index + 1] if index + 1 < len(frequencies) else 2 * frequency - below
        x.append(log(frequency))
        y.append(log(2 * spectrum[frequency] / (above - below)))
    xbar, ybar = mean(x), mean(y)
    slope = fsum((a - xbar) * (b - ybar) for a, b in zip(x, y)) / fsum((a - xbar) ** 2 for a in x)
    use_curve = False
    weights = {}
    for frequency in frequencies:
        next_count = spectrum.get(frequency + 1, 0)
        smooth = (frequency + 1) * exp(slope * log1p(1 / frequency))
        if not next_count:
            use_curve = True
        if not use_curve:
            ratio = next_count / spectrum[frequency]
            empirical = (frequency + 1) * ratio
            tolerance = 1.96 * (frequency + 1) * sqrt(ratio * (1 + ratio) / spectrum[frequency])
            use_curve = abs(empirical - smooth) <= tolerance
        weights[frequency] = smooth if use_curve else empirical
    return weights, slope


def evaluate(rows, params):
    weeks = sorted({row["work_week"] for row in rows})
    if len(weeks) < params.holdout_weeks + 3:
        raise ValueError("At least three historical weeks must precede the holdout.")
    holdout_start = weeks[-params.holdout_weeks]
    train = [row for row in rows if row["work_week"] < holdout_start]
    holdout = [row for row in rows if row["work_week"] >= holdout_start]
    history = Counter(_key(row) for row in train)
    latest = Counter(_key(row) for row in holdout)
    spectrum = Counter(history.values())
    unseen_mass = spectrum[1] / len(train)
    weights, slope = _frequency_weights(spectrum)
    weighted_total = fsum(spectrum[count] * weight for count, weight in weights.items())
    result = []
    for language, office in sorted(history.keys() | latest.keys()):
        count = history[language, office]
        probability = (1 - unseen_mass) * weights[count] / weighted_total if count else 0.0
        latest_count = latest[language, office]
        result.append({
            "id": f"{language}:{office}", "language": language, "office": office,
            "historical_requests": count, "holdout_requests": latest_count,
            "smoothed_probability": round(probability, 8),
            "frequency_band": "unseen" if not count else "sparse" if count <= 2 else "established",
            "review": bool(latest_count and count <= 2),
        })
    actual_unseen = sum(count for key, count in latest.items() if key not in history) / len(holdout)
    return {
        "metrics": {"unseen_share_error": round(abs(actual_unseen - unseen_mass), 8),
                    "observed_unseen_share": round(actual_unseen, 8), "estimated_unseen_mass": round(unseen_mass, 8)},
        "diagnostics": {"training_rows": len(train), "holdout_rows": len(holdout),
                        "first_holdout_week": holdout_start, "training_frequency_classes": dict(sorted(spectrum.items())),
                        "smoothing_slope": round(slope, 8), "seen_probability_mass": round(1 - unseen_mass, 8)},
        "records": result,
    }
