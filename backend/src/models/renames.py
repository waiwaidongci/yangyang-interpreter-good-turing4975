SUPPORTED_FIELDS = "id, ledger_seq, office, old_language, new_language, effective_week"


def lock(conn):
    """Serializes every writer to the rename/slip ledger for the rest of the transaction."""
    conn.execute("SELECT pg_advisory_xact_lock(71929)")


def next_seq(conn):
    return conn.execute("SELECT nextval('handoff_ledger_seq') AS value").fetchone()["value"]


def film(conn, seq):
    return conn.execute(
        f"SELECT {SUPPORTED_FIELDS} FROM language_renames WHERE ledger_seq <= %s ORDER BY ledger_seq",
        (seq,),
    ).fetchall()


def insert(conn, seq, data, actor_id):
    return conn.execute(
        f"""INSERT INTO language_renames(ledger_seq,office,old_language,new_language,effective_week,recorded_by)
        VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(office,old_language) DO NOTHING
        RETURNING {SUPPORTED_FIELDS}, recorded_at""",
        (seq, data.office, data.old_language, data.new_language, data.effective_week, actor_id),
    ).fetchone()


def by_old_spelling(conn, office, old_language):
    return conn.execute(
        f"SELECT {SUPPORTED_FIELDS}, recorded_at FROM language_renames WHERE office=%s AND old_language=%s",
        (office, old_language),
    ).fetchone()


def recent(conn, limit, offset):
    return conn.execute(
        f"SELECT {SUPPORTED_FIELDS}, recorded_at FROM language_renames "
        "ORDER BY ledger_seq DESC LIMIT %s OFFSET %s", (limit, offset),
    ).fetchall()
