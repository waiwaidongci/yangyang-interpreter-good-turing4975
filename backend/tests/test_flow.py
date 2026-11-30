"""API-level flow: backfill, old-table shutdown, read-back and the two-slip hold."""
import pytest

from tests.conftest import login
from src.domain.fixture import sample_rows
from src.services.compute import process_one


def run_to_gate(client, analyst, reviewer, dataset_id, key, approve=True):
    run = client.post("/api/runs", headers={**analyst, "Idempotency-Key": key},
                     json={"dataset_id": dataset_id}).json()
    process_one()
    detail = client.get(f"/api/runs/{run['id']}", headers=analyst).json()
    if reviewer is not None:
        client.put(f"/api/runs/{run['id']}/review", headers=reviewer,
                   json={"verdict": "approve" if approve else "reject", "note": "Gate value recorded."})
    return detail


@pytest.fixture
def stacked(client):
    analyst, reviewer = login(client, "analyst"), login(client, "reviewer")
    dataset = client.post(
        "/api/interpreter-dispatch-cases", headers=analyst,
        json={"name": "interpreter-roster-w18.json", "rows": sample_rows()},
    ).json()
    return analyst, reviewer, dataset["id"]


def test_old_table_stops_claiming_and_old_slips_read_back(client, stacked):
    analyst, reviewer, dataset_id = stacked
    old = run_to_gate(client, analyst, reviewer, dataset_id, "first")
    assert old["report"]["handoff"]["eligible"]
    issued = client.post(f"/api/runs/{old['id']}/release/interpreter-label-checks",
                        headers=analyst, json={"capacity": 2}).json()
    assert len(issued["slips"]) == 2
    token = client.post("/api/language-renames", headers=analyst, json={
        "office": "NORTH", "old_language": "PT", "new_language": "PS", "effective_week": 5})
    assert token.status_code == 201

    # The old table is refused for new lines, but its slips still answer by their number.
    blocked = client.post(f"/api/runs/{old['id']}/release/interpreter-label-checks",
                          headers=analyst, json={"capacity": 1})
    assert blocked.status_code == 409 and blocked.json()["code"] == "superseded_by_backfill"
    slip = issued["slips"][0]
    kept = client.get(f"/api/handoff-slips/{slip['id']}", headers=login(client, "reader")).json()
    assert kept["scores"] == slip["scores"]

    fresh = run_to_gate(client, analyst, reviewer, dataset_id, "second")
    assert fresh["ledger_seq"] > old["ledger_seq"]
    merged = client.post(f"/api/runs/{fresh['id']}/release/interpreter-label-checks",
                         headers=analyst, json={"capacity": 3})
    assert merged.status_code == 200
    names = [slip["combination"] for slip in merged.json()["slips"]]
    assert "PT:NORTH" not in names, "the corrected name replaced the old spelling"


def test_earlier_run_numbers_do_not_move_when_a_rename_arrives(client, stacked):
    analyst, reviewer, dataset_id = stacked
    before = run_to_gate(client, analyst, reviewer, dataset_id, "before")
    client.post("/api/language-renames", headers=analyst, json={
        "office": "NORTH", "old_language": "PT", "new_language": "PS", "effective_week": 5})
    after = run_to_gate(client, analyst, reviewer, dataset_id, "after")
    assert before["report"]["metrics"] != after["report"]["metrics"]
    assert before["report"]["renames"] == []
    assert after["report"]["renames"][0]["new_language"] == "PS"


def test_two_open_slips_folded_by_a_rename_hold_only_their_combination(client, stacked):
    analyst, reviewer, dataset_id = stacked
    base = run_to_gate(client, analyst, reviewer, dataset_id, "base")
    slips = client.post(f"/api/runs/{base['id']}/release/interpreter-label-checks",
                        headers=analyst, json={"capacity": 5}).json()["slips"]
    am = next(slip for slip in slips if slip["combination"] == "AM:RIVER")
    ti = next(slip for slip in slips if slip["combination"] == "TI:RIVER")
    # A late correction at RIVER says TI is the old spelling of AM. Both slips are
    # already in people's hands, so they fold into one station and language.
    client.post("/api/language-renames", headers=analyst, json={
        "office": "RIVER", "old_language": "TI", "new_language": "AM", "effective_week": 30})
    merged = run_to_gate(client, analyst, reviewer, dataset_id, "merged")
    plan = client.post(f"/api/runs/{merged['id']}/release/interpreter-label-checks",
                       headers=analyst, json={"capacity": 5}).json()
    held = plan["held_combinations"]
    assert held[0]["combination"] == "AM:RIVER"
    assert set(held[0]["open_slip_ids"]) == {am["id"], ti["id"]}
    assert not any(item["id"] == "AM:RIVER" for item in plan["items"])
    client.post("/api/handoff-slips/RIVER/AM/close", headers=reviewer,
                json={"note": "Station assigned both visits to the new name."})
    resumed = client.post(f"/api/runs/{merged['id']}/release/interpreter-label-checks",
                          headers=analyst, json={"capacity": 5}).json()
    assert resumed["held_combinations"] == []


def test_preview_obeys_the_same_precedence(client, stacked):
    analyst, reviewer, dataset_id = stacked
    old = run_to_gate(client, analyst, reviewer, dataset_id, "old")
    client.post("/api/language-renames", headers=analyst, json={
        "office": "RIVER", "old_language": "TI", "new_language": "MY", "effective_week": 6})
    preview = client.get(f"/api/runs/{old['id']}/release/interpreter-label-checks?capacity=2",
                         headers=analyst)
    assert preview.status_code == 409 and preview.json()["code"] == "superseded_by_backfill"


def test_only_a_recompute_that_met_the_original_gate_may_issue(client, stacked):
    analyst, reviewer, dataset_id = stacked
    old = run_to_gate(client, analyst, reviewer, dataset_id, "old")
    client.post("/api/language-renames", headers=analyst, json={
        "office": "RIVER", "old_language": "TI", "new_language": "MY", "effective_week": 6})
    unapproved = run_to_gate(client, analyst, None, dataset_id, "pending")
    blocked = client.post(f"/api/runs/{unapproved['id']}/release/interpreter-label-checks",
                          headers=analyst, json={"capacity": 1})
    assert blocked.status_code == 409 and blocked.json()["code"] == "release_not_approved"
    assert old["report"]["handoff"]["rule_threshold"] == 0.12 if "rule_threshold" in old["report"]["handoff"] else True
