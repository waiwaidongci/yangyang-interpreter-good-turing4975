"""Capacity plans, open-slip de-duplication and the two-slip hold."""
from src.domain import handoff, ledger


RECORDS = [
    {"id": "PS:NORTH", "language": "PS", "office": "NORTH", "historical_requests": 0,
     "holdout_requests": 2, "smoothed_probability": 0.0, "frequency_band": "unseen", "review": True},
    {"id": "OM:RIVER", "language": "OM", "office": "RIVER", "historical_requests": 0,
     "holdout_requests": 1, "smoothed_probability": 0.0, "frequency_band": "unseen", "review": True},
    {"id": "PT:NORTH", "language": "PT", "office": "NORTH", "historical_requests": 2,
     "holdout_requests": 1, "smoothed_probability": 0.013, "frequency_band": "sparse", "review": True},
]


def slip(slip_id, office, language, seq):
    return {"id": slip_id, "office": office, "language": language, "original_language": language,
            "combination": f"{language}:{office}", "original_combination": f"{language}:{office}",
            "ledger_seq": seq}


def test_capacity_zero_keeps_the_waiting_list():
    plan = handoff.issue(RECORDS, 0, [], [])
    assert plan["items"] == [] and plan["unused_slots"] == 0
    assert plan["waiting_ids"] == ["PS:NORTH", "OM:RIVER", "PT:NORTH"]


def test_codes_already_holding_a_slip_are_not_sent_again():
    plan = handoff.issue(RECORDS, 3, [], [slip(1, "NORTH", "PS", 1)])
    assert [item["id"] for item in plan["items"]] == ["OM:RIVER", "PT:NORTH"]
    assert plan["unused_slots"] == 1


def test_two_slips_merged_into_one_combination_are_held():
    # A rename at NORTH folds VP into PS, so the PS:NORTH slip and the VP:NORTH slip
    # now name the same station and language; both wait for the station's word.
    renames = [{"id": 1, "ledger_seq": 5, "office": "NORTH", "old_language": "VP",
                "new_language": "PS", "effective_week": 30}]
    plan = handoff.issue(RECORDS, 3, renames, [slip(1, "NORTH", "PS", 1), slip(2, "NORTH", "VP", 2)])
    assert plan["held_combinations"] == [{
        "combination": "PS:NORTH", "open_slip_ids": [1, 2],
        "reason": "two_open_slips_became_one_combination", "action": "await_station_disposition"}]
    assert [item["id"] for item in plan["items"]] == ["OM:RIVER", "PT:NORTH"]


def test_unrelated_combinations_still_go_out_while_one_is_held():
    renames = [{"id": 1, "ledger_seq": 5, "office": "NORTH", "old_language": "VP",
                "new_language": "PS", "effective_week": 30}]
    plan = handoff.issue(RECORDS, 1, renames, [slip(1, "NORTH", "PS", 1), slip(2, "NORTH", "VP", 2)])
    assert [item["id"] for item in plan["items"]] == ["OM:RIVER"]
    assert plan["held_combinations"][0]["combination"] == "PS:NORTH"


def test_correction_chain_follows_each_step():
    renames = [
        {"id": 1, "ledger_seq": 1, "office": "RIVER", "old_language": "A", "new_language": "B", "effective_week": 3},
        {"id": 2, "ledger_seq": 2, "office": "RIVER", "old_language": "B", "new_language": "C", "effective_week": 9},
    ]
    assert ledger.current_language(renames, "RIVER", "A") == "C"
    assert ledger.current_language(renames, "NORTH", "A") == "A"
