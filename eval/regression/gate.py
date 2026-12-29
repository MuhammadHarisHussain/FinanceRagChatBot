"""Regression: no quality score may fall below the accepted baseline. Speed depends on the computer, so it only warns."""
ALLOWED = 0.02  # two percentage points


def compare(card, baseline):
    failures, warnings = [], []
    now = {(step, m["name"]): m for step, metrics in card["steps"].items() for m in metrics}
    before = {(step, m["name"]): m for step, metrics in baseline["steps"].items() for m in metrics}
    for key, old in before.items():
        new, name = now.get(key), " / ".join(key)
        if old["value"] is None:
            continue
        if new is None or new["value"] is None:
            failures.append(f"{name}: no longer measured")
        elif old["better"] == "lower":
            if new["value"] > old["value"] * 1.5:
                warnings.append(f"{name}: {old['value']} -> {new['value']} {old['unit']}")
        elif new["value"] < old["value"] - ALLOWED:
            failures.append(f"{name}: {old['value']:.1%} -> {new['value']:.1%}")
        elif (new["n"] or 0) < (old["n"] or 0) * .8:
            failures.append(f"{name}: measured on {new['n']} items instead of {old['n']}")
    return failures, warnings
