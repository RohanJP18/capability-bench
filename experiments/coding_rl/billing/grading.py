"""Private service-credit truth and offline grader mutation checks."""

from inspect import getsource


def oracle(request: dict, rules: dict) -> list[int]:
    """Index the latest known revisions and integrate cents over two prefixes."""
    answers = []
    for query in request["queries"]:
        latest = {}
        cutoff = query["as_of"] + rules["include_tick"]
        for row in request["credits"]:
            if row["account"] != query["account"] or row["logged"] >= cutoff:
                continue
            key = (row["item"], row["service"] if rules["per_service"] else None)
            rank = (row["logged"], row["seq"] if rules["high_seq"] else -row["seq"])
            if key not in latest or rank > latest[key][0]:
                latest[key] = (rank, row)

        total = 0
        for _, row in latest.values():
            days = row["stop"] - row["start"] + rules["include_stop"]
            left = max(0, query["lo"] - row["start"])
            right = min(days, query["hi"] + rules["include_hi"] - row["start"])
            if left >= right:
                continue
            base, extra = divmod(row["cents"], days)
            total += (right - left) * base
            if rules["early"]:
                total += min(extra, right) - min(extra, left)
            else:
                total += max(0, right - (days - extra)) - max(0, left - (days - extra))
        answers.append(total)
    return answers


def alternative(request: dict, rules: dict) -> list[int]:
    """Tiny-instance reference. Eliminate dominated rows, then construct daily shares."""
    answers = []
    for q in request["queries"]:
        visible = [
            r
            for r in request["credits"]
            if r["account"] == q["account"]
            and (r["logged"] < q["as_of"] or (r["logged"] == q["as_of"] and rules["include_tick"]))
        ]
        amount = 0
        for r in visible:
            for other in visible:
                if other["item"] != r["item"]:
                    continue
                if rules["per_service"] and other["service"] != r["service"]:
                    continue
                if other["logged"] > r["logged"]:
                    break
                better_seq = (
                    other["seq"] > r["seq"] if rules["high_seq"] else other["seq"] < r["seq"]
                )
                if other["logged"] == r["logged"] and better_seq:
                    break
            else:
                dates = list(range(r["start"], r["stop"]))
                if rules["include_stop"]:
                    dates.append(r["stop"])
                if not rules["early"]:
                    dates.reverse()
                shares = [r["cents"] // len(dates)] * len(dates)
                for i in range(r["cents"] - sum(shares)):
                    shares[i] += 1
                for day, cents in zip(dates, shares, strict=True):
                    if q["lo"] <= day < q["hi"] or (day == q["hi"] and rules["include_hi"]):
                        amount += cents
        answers.append(amount)
    return answers


def verify(task: dict, outputs: list) -> bool:
    """Grade the entire batch of decoded JSON responses in input order."""
    cases = task["cases"]
    if not cases or type(outputs) is not list or len(outputs) != len(cases):
        return False
    for request, actual in zip(cases, outputs, strict=False):
        expected = oracle(request, task["rules"])
        if type(actual) is not list or len(actual) != len(expected):
            return False
        for cents, answer in zip(actual, expected, strict=False):
            if type(cents) is not int or cents != answer:
                return False
    return True


def mutation_report() -> dict[str, bool]:
    """Run the same fixed acceptance corpus against isolated copies of the actual grader."""
    row = dict(account="A", item="i", service="s", start=1, stop=4, logged=5, seq=1, cents=8)
    query = dict(account="A", as_of=5, lo=1, hi=3)
    task = {
        "rules": dict(
            include_tick=True,
            high_seq=True,
            per_service=True,
            include_stop=False,
            include_hi=False,
            early=True,
        ),
        "cases": [
            {
                "credits": [row, dict(row, seq=0, cents=12), dict(row, logged=3, cents=15)],
                "queries": [query, dict(query, as_of=2)],
            },
            {"credits": [], "queries": [query]},
        ],
    }
    # Two days at three cents, no known credit, then an empty ledger.
    trials = [
        ([[6, 0], [0]], True),
        ([[6, 0]], False),
        ([[6, 0], []], False),
        ([[6, 0], [False]], False),
        ([[6, 0], [1]], False),
        ([[0, 6], [0]], False),
    ]
    mutations = {
        "missing_case": ("len(outputs) != len(cases)", "False"),
        "missing_query": ("len(actual) != len(expected)", "False"),
        "loose_integer": ("type(cents) is not int", "False"),
        "one_cent_slack": ("cents != answer", "abs(cents - answer) > 1"),
        "unordered_queries": ("zip(actual, expected,", "zip(sorted(actual), sorted(expected),"),
        "wrong_cutoff": (' + rules["include_tick"]', ""),
        "earliest_revision": ("rank > latest", "rank < latest"),
        "round_down_only": ('divmod(row["cents"], days)', '(row["cents"] // days, 0)'),
    }
    if any(verify(task, outputs) != expected for outputs, expected in trials):
        raise RuntimeError("Baseline grader failed the mutation corpus")
    source = getsource(oracle) + "\n" + getsource(verify)
    report = {}
    for name, (old, new) in mutations.items():
        if source.count(old) != 1:
            raise RuntimeError(f"Missing or ambiguous grader mutation: {name}")
        namespace = {}
        # Only these two local functions and literal edits enter the compiler.
        exec(source.replace(old, new), namespace)
        report[name] = any(namespace["verify"](task, out) != want for out, want in trials)
    return report
