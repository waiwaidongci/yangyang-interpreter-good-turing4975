"""Give on-call contacts first to recent codes with no reference history."""
from src.domain import ledger


def order_key(row):
    return (row["historical_requests"] > 0, -row["holdout_requests"],
            row["smoothed_probability"], row["office"], row["language"])


def candidates(records):
    return sorted((row for row in records if row["review"]), key=order_key)


def issue(records, capacity, renames, open_slips):
    """Fill one capacity-limited plan from the newest merged-name recompute.

    Codes already covered by an open slip stay with that slip and are not re-sent.
    When a late correction collapses two open slips into one station and language,
    that combination waits for the station's word; every other code goes out.
    """
    folded = [
        {
            "combination": ledger.combination(
                slip["office"], ledger.current_language(renames, slip["office"], slip["language"]),
            ),
            "original_combination": slip["combination"],
            "original_language": slip["original_language"],
            "id": slip["id"],
        }
        for slip in open_slips
    ]
    counts = {}
    for entry in folded:
        counts[entry["combination"]] = counts.get(entry["combination"], 0) + 1
    frozen = sorted(name for name, count in counts.items() if count > 1)
    covered = {entry["combination"] for entry in folded} | {entry["original_combination"] for entry in folded}
    remaining = [row for row in candidates(records) if row["id"] not in covered and row["id"] not in frozen]
    items = [
        dict(row, assignment="confirm_interpreter_contact", combination=row["id"],
             scores={key: row[key] for key in ("historical_requests", "holdout_requests",
                                               "smoothed_probability", "frequency_band", "review")})
        for row in remaining[:capacity]
    ]
    held = [
        {"combination": name,
         "open_slip_ids": [entry["id"] for entry in folded if entry["combination"] == name],
         "reason": "two_open_slips_became_one_combination",
         "action": "await_station_disposition"}
        for name in frozen
    ]
    slots = {}
    for row in items:
        slots[row["office"]] = slots.get(row["office"], 0) + 1
    return {
        "items": items, "capacity_unit": "on_call_contact_check", "station_slots": slots,
        "unused_slots": capacity - len(items), "held_combinations": held,
        "unseen_combinations": sum(row["frequency_band"] == "unseen" for row in candidates(records)),
        "waiting_ids": [row["id"] for row in remaining[capacity:]],
    }
