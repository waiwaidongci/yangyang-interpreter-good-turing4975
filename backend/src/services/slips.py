"""Contact slips: issuing from the newest merged recompute, reading old slips, dispositions."""
from src.database import pool
from src.domain import handoff, ledger
from src.enums import Verdict
from src.errors import Problem
from src.models import audit, reviews, renames, runs, slips


def _approved(conn, run_id):
    review = reviews.retrieve(conn, run_id)
    return review is not None and review["verdict"] == Verdict.APPROVE


def _eligible(run):
    gate = (run["report"] or {}).get("handoff") or {}
    return run["state"] == "succeeded" and gate.get("eligible") is True


def _covers(run, current):
    return not ledger.uncovered(run["renames"], current)


def _latest_merged(conn, current):
    """The recompute entered last among those that read every correction now in force."""
    for candidate in conn.execute(
        "SELECT * FROM runs ORDER BY created_at DESC, id DESC",
    ).fetchall():
        if _covers(candidate, current):
            return candidate
    return None


def _check(conn, run_id):
    """Gate and precedence for anything that issues or previews slip lines."""
    seq = renames.next_seq(conn)
    current = ledger.film(renames.film(conn, seq))
    run = runs.retrieve(conn, run_id)
    if run is None:
        raise Problem(404, "run_missing", "Run was not found.")
    if run["state"] != "succeeded":
        raise Problem(409, "run_not_complete", "Contact slips require a successful run.")
    if not run["report"]["handoff"]["eligible"]:
        raise Problem(409, "gate_not_met", "Contact slips require a recompute that met the release gate.")
    if not _approved(conn, run_id):
        raise Problem(409, "release_not_approved", "Publication requires reviewer approval.")
    # After a backfill the old table stops issuing: a run whose film predates a booked
    # correction can never serve, and neither can an earlier merged one.
    if not _covers(run, current):
        raise Problem(409, "superseded_by_backfill",
                      "The old table stopped issuing claims. Recompute the merged names and issue "
                      "from the newest recompute approved at the original gate.")
    latest = _latest_merged(conn, current)
    # Only a run entered after this one can overtake it: the ledger orders by entry,
    # not by when a worker happens to finish.
    if latest is not None and latest["id"] != run_id and latest["ledger_seq"] > run["ledger_seq"]:
        if _eligible(latest) and _approved(conn, latest["id"]):
            raise Problem(409, "superseded_by_backfill",
                          "The old table stopped issuing claims. Issue from the newest merged-name "
                          "recompute, approved at the original gate.")
        raise Problem(409, "recompute_required",
                      "The newest merged-name recompute is not yet approved at the original gate.")
    return run, current, seq


def preview(run_id, capacity):
    """Same gate and precedence as issuing, but books nothing."""
    with pool.connection() as conn:
        renames.lock(conn)
        run, current, _seq = _check(conn, run_id)
        plan = handoff.issue(run["report"]["artifact"]["records"], capacity, current,
                             [dict(row) for row in slips.open_slips(conn)])
    return {**plan, "capacity": capacity, "release_id": run_id,
            "dataset_sha256": run["report"]["dataset_sha256"],
            "action": run["report"]["handoff"]["action"]}


def issue(run_id, capacity, actor_id):
    with pool.connection() as conn:
        renames.lock(conn)
        run, current, seq = _check(conn, run_id)
        plan = handoff.issue(run["report"]["artifact"]["records"], capacity, current,
                             [dict(row) for row in slips.open_slips(conn)])
        issued = []
        for position, item in enumerate(plan["items"], start=1):
            issued.append(slips.create(
                conn, renames.next_seq(conn), run_id, item["office"], item["language"],
                item["language"], capacity, position, item["scores"], actor_id,
            ))
        audit.record(conn, actor_id, "slips.issued", run_id, {
            "capacity": capacity, "slip_ids": [row["id"] for row in issued],
            "held": [entry["combination"] for entry in plan["held_combinations"]],
        })
        return {**plan, "capacity": capacity, "release_id": run_id,
                "dataset_sha256": run["report"]["dataset_sha256"],
                "action": run["report"]["handoff"]["action"], "slips": issued}


def read(slip_id):
    """Old slips answer by their own number and keep the scores they carried."""
    with pool.connection() as conn:
        row = conn.execute(
            f"SELECT {slips.SUMMARY} FROM handoff_slips WHERE id=%s", (slip_id,),
        ).fetchone()
    if row is None:
        raise Problem(404, "slip_missing", "Contact slip was not found.")
    return row


def close(office, language, actor_id, note):
    """The station confirms where the two merged slips go; the combination can resume."""
    with pool.connection() as conn:
        renames.lock(conn)
        seq = renames.next_seq(conn)
        current = ledger.film(renames.film(conn, seq))
        targets = [
            row["id"] for row in slips.open_slips(conn)
            if row["office"] == office
            and ledger.current_language(current, row["office"], row["language"]) == language
        ]
        closed = slips.close(conn, targets, actor_id, note)
        audit.record(conn, actor_id, "slips.closed", "handoff_slips",
                     {"slip_ids": [row["id"] for row in closed], "office": office,
                      "language": language, "disposition": note})
        return {"closed": closed, "combination": ledger.combination(office, language)}
