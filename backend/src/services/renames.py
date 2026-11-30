"""Late language renames share one append-only ledger with issued contact slips."""
from src.database import pool
from src.domain import ledger
from src.errors import Problem
from src.models import audit, renames


def record(data, actor_id):
    with pool.connection() as conn:
        renames.lock(conn)
        seq = renames.next_seq(conn)
        created = renames.insert(conn, seq, data, actor_id)
        if created is None:
            existing = renames.by_old_spelling(conn, data.office, data.old_language)
            if (existing["new_language"] == data.new_language
                    and existing["effective_week"] == data.effective_week):
                return existing
            raise Problem(409, "rename_conflict",
                          "That station and old writing already map to a different corrected name.")
        audit.record(conn, actor_id, "rename.recorded", created["id"], {
            "office": created["office"], "old_language": created["old_language"],
            "new_language": created["new_language"], "effective_week": created["effective_week"],
            "ledger_seq": created["ledger_seq"],
        })
        return created


def list_renames(limit, offset):
    with pool.connection() as conn:
        return renames.recent(conn, limit, offset)


def film(conn, seq):
    """The corrections in force at a ledger position."""
    return ledger.film(renames.film(conn, seq))
