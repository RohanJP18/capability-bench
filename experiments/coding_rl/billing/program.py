"""A fixed worker grammar with six independent policy decisions."""

from random import Random


def instruction(rules: dict) -> str:
    when = "at or before" if rules["include_tick"] else "strictly before"
    tie = "largest" if rules["high_seq"] else "smallest"
    key = "the pair (service, item)" if rules["per_service"] else "item alone across services"
    stop = "including" if rules["include_stop"] else "excluding"
    hi = "including" if rules["include_hi"] else "excluding"
    bonus = "earliest" if rules["early"] else "latest"
    return (
        "Repair solve(request) to reconcile service credits. Keep one JSON request per line and "
        "print a JSON array of integer cent totals per line, one total per query in input order. "
        "Requests have credits and queries arrays. Resolve each query independently. "
        f"Within its account consider only rows logged {when} as_of. A credit is keyed by "
        f"{key}. Choose the greatest logged tick per credit, breaking ties by {tie} seq. "
        "Ranks are unique per credit. Rows can arrive in any order. A revision replaces the "
        "whole earlier credit, even when it moves outside the query window or sets cents to zero. "
        f"Distribute each selected credit from start through stop ({stop} stop) in whole days. "
        f"Divide cents equally, assigning one extra cent to each of the {bonus} days until the "
        f"remainder runs out. Sum shares on days from lo through hi ({hi} hi). Both lower "
        "bounds count. Ticks, seq and days are integers with start < stop and lo < hi. "
        "Cents are nonnegative integers and may exceed 2**53."
    )


def design(seed: int, level: int) -> tuple[dict, str, list[dict], int]:
    """Render from trusted symbols only. The seed never enters the Python source."""
    if type(seed) is not int or type(level) is not int or level not in (1, 2, 3):
        raise ValueError("Expected an integer seed and level 1, 2 or 3")
    rng = Random(f"service-credit-v1/design/{seed}")
    r = rng.choice(("entry", "row", "revision", "record"))
    q = rng.choice(("query", "window", "request_line"))
    table = rng.choice(("selected", "balances", "latest", "by_key"))
    n = rng.choice(("span", "length", "days"))
    i = rng.choice(("offset", "index", "position"))
    options = {
        "include_tick": (f'{r}["logged"] < {q}["as_of"]', f'{r}["logged"] <= {q}["as_of"]'),
        "high_seq": (f'tie = -{r}["seq"]', f'tie = {r}["seq"]'),
        "per_service": (f'key = {r}["item"]', f'key = ({r}["service"], {r}["item"])'),
        "include_stop": (f'{n} = {r}["stop"] - start', f'{n} = {r}["stop"] - start + 1'),
        "include_hi": (f'day < {q}["hi"]', f'day <= {q}["hi"]'),
        "early": (f"bonus = {i} >= {n} - spare", f"bonus = {i} < spare"),
    }
    rules = {name: bool(rng.getrandbits(1)) for name in options}
    sites = rng.sample(list(options), 4)
    broken = set(rng.sample(sites, level))
    choices = {name: rules[name] ^ (name in broken) for name in options}
    snippets = {name: pair[choices[name]] for name, pair in options.items()}
    edits = [{"old": snippets[site], "new": options[site][not choices[site]]} for site in sites]
    answer_mask = sum(1 << bit for bit, site in enumerate(sites) if site in broken)
    source = f"""def solve(request):
    def order({r}):
        {snippets["high_seq"]}
        return {r}["logged"], tie

    history = sorted(request["credits"], key=order)
    totals = []
    for {q} in request["queries"]:
        {table} = {{}}
        for {r} in history:
            if {r}["account"] == {q}["account"] and {snippets["include_tick"]}:
                {snippets["per_service"]}
                {table}[key] = {r}
        total = 0
        for {r} in {table}.values():
            start = {r}["start"]
            {snippets["include_stop"]}
            daily, spare = divmod({r}["cents"], {n})
            for {i} in range({n}):
                day = start + {i}
                if {q}["lo"] <= {snippets["include_hi"]}:
                    {snippets["early"]}
                    total += daily + bonus
        totals.append(total)
    return totals


if __name__ == "__main__":
    import json
    import sys

    for line in sys.stdin:
        print(json.dumps(solve(json.loads(line))), flush=True)
"""
    return rules, source, edits, answer_mask


def trusted(task: dict, mask: int) -> list:
    """Run only a newly rendered fixed program, never source from the observation."""
    if type(mask) is not int or mask not in range(16):
        raise ValueError("Expected a four-bit mask")
    _, source, edits, _ = design(task["seed"], task["level"])
    if task["public"]["starter"] != source or task["public"]["edits"] != edits:
        raise ValueError("Unexpected worker or edits")
    for bit, edit in enumerate(edits):
        if mask & (1 << bit):
            if source.count(edit["old"]) != 1:
                raise ValueError("Edit no longer has a unique anchor")
            source = source.replace(edit["old"], edit["new"])
    namespace = {"__name__": "_generated_service_credit"}
    exec(source, namespace)
    return [namespace["solve"](request) for request in task["cases"]]
