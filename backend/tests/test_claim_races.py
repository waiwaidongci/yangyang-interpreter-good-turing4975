"""Two claims that race must not hand the same combination to two people."""
import concurrent.futures

from src.database import pool
from src.domain.fixture import sample_rows
from src.services import slips
from src.services.compute import process_one


def _seed(client):
    from tests.conftest import login
    analyst = login(client, "analyst")
    reviewer = login(client, "reviewer")
    dataset = client.post("/api/interpreter-dispatch-cases", headers=analyst,
                          json={"name": "interpreter-roster-w18.json", "rows": sample_rows()}).json()
    run = client.post("/api/runs", headers={**analyst, "Idempotency-Key": "race"},
                     json={"dataset_id": dataset["id"]}).json()
    process_one()
    client.put(f"/api/runs/{run['id']}/review", headers=reviewer,
               json={"verdict": "approve", "note": "Gate recorded."})
    return run["id"], reviewer


def test_racing_claims_never_duplicate_a_combination(client):
    run_id, reviewer = _seed(client)
    with pool.connection() as conn:
        actor = conn.execute("SELECT id FROM users WHERE username='reviewer'").fetchone()["id"]

    def claim():
        return [row["combination"] for row in slips.issue(run_id, 1, actor)["slips"]]

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool_executor:
        results = list(pool_executor.map(lambda _: claim(), range(4)))
    handed_out = [name for batch in results if batch for name in batch]
    assert len(handed_out) == len(set(handed_out)), "a combination was handed out twice"
    # One open slip per reviewer attempt at a time; the first claim takes the top
    # candidate and the rest take distinct next ones (or come back empty).
    assert handed_out
