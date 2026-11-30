"""Role boundaries for recording a rename and reading or closing slips."""
import pytest

from tests.conftest import login


RENAME = {"office": "RIVER", "old_language": "AM", "new_language": "PS", "effective_week": 5}


def test_readers_cannot_record_renames(client):
    reader = login(client, "reader")
    assert client.post("/api/language-renames", headers=reader, json=RENAME).status_code == 403


def test_analysts_record_renames_but_only_reviewers_close_slips(client):
    analyst = login(client, "analyst")
    recorded = client.post("/api/language-renames", headers=analyst, json=RENAME)
    assert recorded.status_code == 201 and recorded.json()["ledger_seq"] == 1
    assert client.post("/api/handoff-slips/RIVER/PS/close", headers=analyst,
                       json={"note": "Station assigned both visits."}).status_code == 403


def test_duplicate_rename_is_idempotent_and_a_conflict_is_refused(client):
    analyst = login(client, "analyst")
    first = client.post("/api/language-renames", headers=analyst, json=RENAME)
    again = client.post("/api/language-renames", headers=analyst, json=RENAME)
    assert again.status_code == 201 and again.json()["id"] == first.json()["id"]
    conflict = client.post("/api/language-renames", headers=analyst,
                           json={**RENAME, "new_language": "ZZ"})
    assert conflict.status_code == 409 and conflict.json()["code"] == "rename_conflict"


def test_rename_requires_a_different_new_name(client):
    analyst = login(client, "analyst")
    same = client.post("/api/language-renames", headers=analyst,
                       json={**RENAME, "new_language": "AM"})
    assert same.status_code == 422
