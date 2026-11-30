"""Give on-call contacts first to recent codes with no reference history."""


def plan(records, capacity):
    candidates = [row for row in records if row["review"]]
    candidates.sort(key=lambda row: (row["historical_requests"] > 0, -row["holdout_requests"],
                                     row["smoothed_probability"], row["office"], row["language"]))
    items = [dict(row, assignment="confirm_interpreter_contact") for row in candidates[:capacity]]
    office_slots = {}
    for row in items:
        office = row["office"]
        office_slots[office] = office_slots.get(office, 0) + 1
    return {"items": items, "capacity_unit": "on_call_contact_check",
            "station_slots": office_slots, "unused_slots": capacity - len(items),
            "unseen_combinations": sum(row["frequency_band"] == "unseen" for row in candidates),
            "waiting_ids": [row["id"] for row in candidates[capacity:]]}
