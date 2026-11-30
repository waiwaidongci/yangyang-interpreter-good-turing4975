"""Late language renames, as one ledger film shared by recomputes and claims."""

FIELDS = ("id", "ledger_seq", "office", "old_language", "new_language", "effective_week")


def film(records):
    """Normalize ledger entries so a run can carry the exact film it was opened on."""
    return [
        {field: record[field] for field in FIELDS}
        for record in sorted(records, key=lambda record: record["ledger_seq"])
    ]


def canonical(records, office, language):
    """Follow corrections at one station until they settle on the corrected name."""
    for _ in range(len(records) + 1):
        for rule in sorted(records, key=lambda record: record["ledger_seq"]):
            if rule["office"] == office and rule["old_language"] == language:
                language = rule["new_language"]
                break
        else:
            return language
    return language


def canonicalize(rows, records):
    """Fold old writings into their corrected name at the same station.

    A correction starts at its effective week. Earlier weeks keep the old writing, so
    the holdout split still sees the history that predates the correction.
    """
    rules = sorted(records, key=lambda record: record["ledger_seq"])
    rewritten = []
    for row in rows:
        language = row["language"]
        for rule in rules:
            if rule["office"] == row["office"] and rule["old_language"] == language:
                if row["work_week"] >= rule["effective_week"]:
                    language = rule["new_language"]
                break
        rewritten.append({**row, "language": language})
    return rewritten


def current_language(records, office, language):
    """Name a combination as of the claim, when every recorded correction applies."""
    return canonical(records, office, language)


def combination(office, language):
    return f"{language}:{office}"


def uncovered(run_renames, ledger_renames):
    """Old writings in the ledger that a run's film does not yet name.

    A run opened before a correction was booked cannot be the table new claims come
    from, even once the correction exists: only a recompute that read it may serve.
    """
    covered = {(rule["office"], rule["old_language"]) for rule in run_renames}
    return sorted(
        (rule["office"], rule["old_language"])
        for rule in ledger_renames
        if (rule["office"], rule["old_language"]) not in covered
    )
