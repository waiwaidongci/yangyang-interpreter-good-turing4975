"""Eighteen weeks of synthetic station dispatch labels and notice times."""
from random import Random


def sample_rows():
    rng = Random(6041)
    cells = (
        ("AR", "NORTH", 37), ("ES", "RIVER", 30), ("SO", "NORTH", 23),
        ("ZH", "RIVER", 17), ("VI", "NORTH", 14), ("FR", "RIVER", 10),
        ("FA", "NORTH", 6), ("UR", "RIVER", 4), ("RO", "RIVER", 3),
        ("PT", "NORTH", 2), ("AM", "RIVER", 1), ("TI", "RIVER", 1), ("KU", "NORTH", 1), ("MY", "NORTH", 1),
    )
    historical = [(language, office) for language, office, count in cells for _ in range(count)]
    rng.shuffle(historical)
    recent = rng.choices(historical, k=24)
    recent.extend([("PS", "NORTH"), ("PS", "NORTH"), ("OM", "RIVER"), ("PT", "NORTH"),
                   ("TI", "RIVER"), ("AM", "RIVER")])
    rng.shuffle(recent)
    return [
        {"id": f"dispatch-{index + 1:03d}", "language": language, "office": office, "work_week": index // 10 + 1,
         "notice_hours": round(rng.uniform(2, 96), 1)}
        for index, (language, office) in enumerate(historical + recent)
    ]
