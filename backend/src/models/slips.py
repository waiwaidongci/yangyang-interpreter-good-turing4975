"""Contact slips issued from an approved recompute, keyed by their ledger position."""
from psycopg.types.json import Jsonb


SUMMARY = """id, ledger_seq, run_id, office, language, original_language, combination,
original_combination, capacity, position, scores, status, issued_at, closed_at, disposition"""


def open_slips(conn):
    return conn.execute(
        f"SELECT {SUMMARY} FROM handoff_slips WHERE status='open' ORDER BY ledger_seq, position"
    ).fetchall()


def create(conn, seq, run_id, office, language, original_language, capacity, position, scores, actor_id):
    return conn.execute(
        f"""INSERT INTO handoff_slips(ledger_seq,run_id,office,language,original_language,
            combination,original_combination,capacity,position,scores,issued_by)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING {SUMMARY}""",
        (seq, run_id, office, language, original_language, f"{language}:{office}",
         f"{original_language}:{office}", capacity, position, Jsonb(scores), actor_id),
    ).fetchone()


def close(conn, slip_ids, actor_id, disposition):
    if not slip_ids:
        return []
    return conn.execute(
        f"""UPDATE handoff_slips SET status='closed', closed_by=%s, closed_at=now(), disposition=%s
        WHERE id = ANY(%s) AND status='open' RETURNING {SUMMARY}""",
        (actor_id, disposition, list(slip_ids)),
    ).fetchall()
