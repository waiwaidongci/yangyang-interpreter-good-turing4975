"""Ledger order, not arrival order, decides rename-versus-claim races."""
from src.domain.fixture import sample_rows
from src.services import slips
from src.services.compute import process_one


def reviewer_user():
    from src.database import pool
    from src.models import users
    with pool.connection() as conn:
        return users.by_username(conn, "reviewer")["id"]


def _seed(client):
    from tests.conftest import login
    analyst = login(client, "analyst")
    reviewer = login(client, "reviewer")
    dataset = client.post("/api/interpreter-dispatch-cases", headers=analyst,
                          json={"name": "interpreter-roster-w18.json", "rows": sample_rows()}).json()
    return analyst, reviewer, dataset["id"]


def _run(client, analyst, reviewer, dataset_id, key, approve=True):
    run = client.post("/api/runs", headers={**analyst, "Idempotency-Key": key},
                     json={"dataset_id": dataset_id}).json()
    process_one()
    detail = client.get(f"/api/runs/{run['id']}", headers=analyst).json()
    client.put(f"/api/runs/{run['id']}/review", headers=reviewer,
               json={"verdict": "approve" if approve else "reject", "note": "Gate recorded."})
    return detail


def test_a_claim_booked_before_a_rename_keeps_its_table(client):
    analyst, reviewer, dataset_id = _seed(client)
    old = _run(client, analyst, reviewer, dataset_id, "old")
    slips.issue(old["id"], 2, reviewer_user())
    kept = client.get("/api/handoff-slips/1", headers=analyst).json()
    client.post("/api/language-renames", headers=analyst, json={
        "office": "RIVER", "old_language": "TI", "new_language": "MY", "effective_week": 4})
    # The slip already handed out answers by its number with the scores it carried,
    # even though the table it came from can no longer issue new lines.
    assert client.get("/api/handoff-slips/1", headers=analyst).json()["scores"] == kept["scores"]


def test_a_rename_booked_before_a_recompute_is_carried_by_that_recompute(client):
    analyst, reviewer, dataset_id = _seed(client)
    _run(client, analyst, reviewer, dataset_id, "plain")
    client.post("/api/language-renames", headers=analyst, json={
        "office": "RIVER", "old_language": "TI", "new_language": "MY", "effective_week": 4})
    after = _run(client, analyst, reviewer, dataset_id, "merged")
    assert [rule["new_language"] for rule in after["report"]["renames"]] == ["MY"]
    assert client.post(f"/api/runs/{after['id']}/release/interpreter-label-checks",
                       headers=analyst, json={"capacity": 2}).status_code == 200


def test_a_run_entered_before_a_rename_does_not_see_it_even_if_computed_later(client):
    analyst, reviewer, dataset_id = _seed(client)
    queued = client.post("/api/runs", headers={**analyst, "Idempotency-Key": "queued"},
                         json={"dataset_id": dataset_id}).json()
    client.post("/api/language-renames", headers=analyst, json={
        "office": "RIVER", "old_language": "TI", "new_language": "MY", "effective_week": 4})
    process_one()
    detail = client.get(f"/api/runs/{queued['id']}", headers=analyst).json()
    assert detail["report"]["renames"] == []
    client.put(f"/api/runs/{queued['id']}/review", headers=reviewer,
               json={"verdict": "approve", "note": "Gate recorded."})
    refused = client.post(f"/api/runs/{queued['id']}/release/interpreter-label-checks",
                          headers=analyst, json={"capacity": 2})
    assert refused.status_code == 409 and refused.json()["code"] == "superseded_by_backfill"
