"""Handoff criterion for 法律援助生僻语种备班."""


RULE = {"metric": 'unseen_share_error', "operator": '<=', "threshold": 0.12,
        "success_action": 'release_interpreter_rarity_table', "fallback_action": 'collect_more_dispatch_weeks'}


def handoff(result):
    value = result["metrics"][RULE["metric"]]
    eligible = value <= RULE["threshold"]
    return {
        **RULE, "observed": value, "eligible": eligible,
        "action": RULE["success_action"] if eligible else RULE["fallback_action"],
        "review_ids": [row["id"] for row in result["records"] if row["review"]],
    }
