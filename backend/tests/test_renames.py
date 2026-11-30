"""Late renames: effective week, station scoping, and the recompute they trigger."""
from src.domain import algorithm, ledger
from src.domain.contract import Parameters
from src.domain.fixture import sample_rows


def test_correction_begins_at_its_effective_week_and_only_at_its_station():
    rules = [{"id": 1, "ledger_seq": 1, "office": "RIVER", "old_language": "TI",
              "new_language": "AM", "effective_week": 12}]
    rows = [
        {"id": "before", "language": "TI", "office": "RIVER", "work_week": 11, "notice_hours": 1.0},
        {"id": "after", "language": "TI", "office": "RIVER", "work_week": 12, "notice_hours": 1.0},
        {"id": "other-station", "language": "TI", "office": "NORTH", "work_week": 12, "notice_hours": 1.0},
    ]
    rewritten = {row["id"]: row["language"] for row in ledger.canonicalize(rows, rules)}
    assert rewritten == {"before": "TI", "after": "AM", "other-station": "TI"}


def test_merging_names_moves_counts_and_holdout_unseen_share():
    rows = sample_rows()
    base = algorithm.evaluate(rows, Parameters())
    # RIVER renamed a one-off code, TI, to MY. Both were train-only singletons, so the
    # 1-of-1 class keeps one member (the correction must not inflate the reserve).
    rules = [{"id": 1, "ledger_seq": 1, "office": "RIVER", "old_language": "TI",
              "new_language": "MY", "effective_week": 5}]
    merged = algorithm.evaluate(ledger.canonicalize(rows, rules), Parameters())
    assert merged["metrics"]["estimated_unseen_mass"] == base["metrics"]["estimated_unseen_mass"]
    assert merged["metrics"]["unseen_share_error"] <= 0.12
    assert not any(row["language"] == "TI" for row in merged["records"])
    my_river = next(row for row in merged["records"] if row["id"] == "MY:RIVER")
    assert my_river["historical_requests"] == 1


def test_folding_a_seen_code_into_a_new_name_changes_holdout_unseen_share():
    rows = sample_rows()
    base = algorithm.evaluate(rows, Parameters())
    # PT:NORTH trained twice and recurred in the holdout; PS:NORTH appears only in the
    # holdout. Folding PT into PS at NORTH gives PS a history, so its holdout rows stop
    # counting as unseen: the measured share drops toward the reserved mass.
    rules = [{"id": 1, "ledger_seq": 1, "office": "NORTH", "old_language": "PT",
              "new_language": "PS", "effective_week": 5}]
    merged = algorithm.evaluate(ledger.canonicalize(rows, rules), Parameters())
    assert merged["metrics"]["observed_unseen_share"] < base["metrics"]["observed_unseen_share"]
    ps = next(row for row in merged["records"] if row["id"] == "PS:NORTH")
    assert ps["historical_requests"] == 1 and ps["holdout_requests"] == 3
    assert merged["metrics"]["unseen_share_error"] <= 0.12


def test_film_is_stable_and_ordered():
    records = [
        {"id": 9, "ledger_seq": 9, "office": "RIVER", "old_language": "A", "new_language": "B", "effective_week": 3},
        {"id": 2, "ledger_seq": 2, "office": "NORTH", "old_language": "C", "new_language": "D", "effective_week": 4},
    ]
    film = ledger.film(records)
    assert [rule["ledger_seq"] for rule in film] == [2, 9]
    assert set(film[0]) == set(ledger.FIELDS)
