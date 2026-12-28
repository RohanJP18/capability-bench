"""Allowlisted H11 and H12 reports. Only the caller may select public preview inputs."""

import html
import re
import unicodedata

_ARMS = ("preview", "filtered", "supported")
_SIGNALS = {
    "reopened": "reopened issue",
    "linked": "shared issue",
    "regression": "regression",
    "followup": "follow-up",
    "shared_behavior": "shared behavior",
}
# Indexed by solves in a complete six-attempt sample.
_DIFFICULTY = (
    "Fairness audit required",
    "Very difficult",
    "Difficult",
    "Ideal for reward variance",
    "Moderate",
    "Easy",
    "Easy",
)
_USAGE = ("elapsed_ns", "tokens", "cost_micros")
_SLUG = r"[a-z][a-z0-9_-]{0,63}"
_REPOSITORY = r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}"
_SENSITIVE = re.compile(
    r"(?<![a-z0-9])sk[-_]|gh[pousr]_|github_pat_|glpat-|xox[baprs]-|(?:akia|asia)[a-z0-9]{16}|AIza"
    r"|eyJ[a-z0-9_-]+\.[a-z0-9_-]+|[a-z0-9]{32}|[a-f0-9]{24}"
    r"|api[ _-]?key|access[ _-]?key|private|secret|credential|authorization|bearer\s"
    r"|password|passwd|(?:key|token|cookie)\s*[:=]|(?:auth|access|refresh)[ _-]?token"
    r"|_token\b|(?:github|openai)[ -]?token|://[^\s/@]+@"
    r"|##\[|\$\{\{|::[a-z][a-z-]*(?: [^:\n]*)?::"
    r"|hidden|internal|traceback|transcript|failed_nodes|\.env\b|\.git[/\\]"
    r"|\btests?[/\\]|test_[a-z0-9_]+\.py|(?:conftest|_test)\.py|\.py::"
    r"|[/\\](?:users|home|root|tmp|var|runner|work|workspace|\.ssh|\.codex|\.?github)[/\\]",
    re.IGNORECASE,
)


def _require(condition):
    if not condition:
        raise ValueError("Invalid H11 report")


def _text(value, pattern=None):
    # Check the whole field before rendering or shortening. Never stringify evidence.
    if type(value) is not str or len(value) > 32768:
        return "withheld"
    if pattern and not re.fullmatch(pattern, value):
        return "withheld"
    if any(not c.isprintable() and c not in "\n\r\t" for c in value):
        return "withheld"
    if _SENSITIVE.search(unicodedata.normalize("NFKC", value)):
        return "withheld"
    return value


def visible_prompt(value):
    return _text(value) != "withheld"


def _choice(value, choices):
    _require(type(value) is str and value in choices)
    return value


def _number(value):
    _require(type(value) is int and 0 <= value < 2**63)
    return value


def _metrics(record, *keys):
    _require(type(record) is dict)
    return {key: _number(record.get(key)) for key in keys}


def _pair(record):
    return {
        **_metrics(record, "passed", "failed", "skipped", "total", "elapsed_ns"),
        "status": _choice(record.get("status"), ("pass", "fail")),
    }


def _chain(record):
    counts = _metrics(record, "changes", "late_failures", "early_fixed")
    _require(counts["changes"] >= 2 and counts["late_failures"] >= 1 and counts["early_fixed"] >= 1)
    return dict(
        first=_pair(record.get("first")), signal=_choice(record.get("signal"), _SIGNALS), **counts
    )


def _draw(record):
    metrics = _metrics(record, *_USAGE, "changed")
    grade = record.get("grade")
    return {
        **metrics,
        "status": _choice(record.get("status"), ("solved", "failed", "unscored")),
        "reason": _text(record.get("reason"), _SLUG),
        "grade": _pair(grade) if grade is not None else None,
    }


def _usage(draws):
    return {key: sum(d[key] for d in draws) for key in _USAGE}


def _ratio(numerator, denominator):
    # Preserve exact denominators in the repository's integer-only JSON format.
    return dict(numerator=numerator, denominator=denominator) if denominator else None


def _stats(draws):
    times = sorted(d["elapsed_ns"] for d in draws if d["status"] == "solved")
    unscored = [d for d in draws if d["status"] == "unscored"]
    solved = len(times)
    scored = len(draws) - len(unscored)
    middle = solved // 2
    return dict(
        attempts=len(draws),
        scored=scored,
        solved=solved,
        failed=scored - solved,
        unscored=len(unscored),
        solve_rate=_ratio(solved, scored),
        median_solved_ns=(times[middle] + times[(solved - 1) // 2]) // 2 if solved else None,
        unscored_usage=_usage(unscored),
        **_usage(draws),
    )


def _task(record, attempts):
    _require(type(record) is dict and type(record.get("draws")) is list)
    _require(len(record["draws"]) <= attempts)
    identity = record.get("id")
    _require(type(identity) is str and re.fullmatch("[a-fA-F0-9]{64}", identity))
    draws = [_draw(draw) for draw in record["draws"]]
    stats = _stats(draws)
    stats["variance"] = (
        _ratio(stats["solved"] * stats["failed"], attempts**2)
        if stats["scored"] == attempts >= 2
        else None
    )
    task = dict(
        id=identity,
        origin=_text(record.get("origin"), _REPOSITORY),
        arm=_choice(record.get("arm"), _ARMS),
        prompt=_text(record.get("prompt")),
        oracle=_pair(record.get("oracle")),
        noop=_pair(record.get("noop")),
        draws=draws,
        stats=stats,
    )
    # H11 replay checks exact equality with its stored public snapshot.
    if "chain" in record:
        task["chain"] = _chain(record["chain"])
    return task


def _rollup(tasks):
    return dict(
        tasks=len(tasks),
        oracle_pass=sum(t["oracle"]["status"] == "pass" for t in tasks),
        noop_fail=sum(t["noop"]["status"] == "fail" for t in tasks),
        **_stats([draw for t in tasks for draw in t["draws"]]),
    )


def public(run: dict) -> dict:
    """Project the public fields afresh. A draw counts once, regardless of repeated grades."""
    metrics = _metrics(run, "count", "attempts", "seconds", "budget_micros", "scanned")
    _require(type(run.get("tasks")) is list and len(run["tasks"]) <= 20)
    _require(metrics["attempts"] <= 6 and type(run.get("rejected")) is dict)
    rejected = {}
    for reason, count in run["rejected"].items():
        slug = _text(reason, _SLUG)
        rejected[slug] = rejected.get(slug, 0) + _number(count)
    tasks = [_task(task, metrics["attempts"]) for task in run["tasks"]]
    return dict(
        **metrics,
        mode=_choice(run.get("mode"), ("controls", "api", "codex", "replay")),
        model=_text(run.get("model"), r"[A-Za-z0-9_./-]{0,100}"),
        rejected=dict(sorted(rejected.items())),
        tasks=tasks,
        overall=_rollup(tasks),
        by_arm={
            arm: _rollup(group) for arm in _ARMS if (group := [t for t in tasks if t["arm"] == arm])
        },
    )


def _duration(ns):
    if ns is None:
        return "n/a"
    if 0 < ns < 10_000_000:
        return "<0.01s"
    minutes, rest = divmod((ns + 5_000_000) // 10_000_000, 6000)
    seconds, fraction = divmod(rest, 100)
    text = f"{minutes}m {seconds:02}" if minutes else str(seconds)
    return text + (f".{fraction:02}s" if fraction else "s")


def _money(micros):
    whole, part = divmod(micros, 1_000_000)
    cents = f"{part:06}".rstrip("0").ljust(2, "0")
    return "$" + f"{whole}.{cents}"


def _attempts(n):
    return f"{n} attempt" if n == 1 else f"{n} attempts"


def _rate(stats):
    if not stats["scored"]:
        return "n/a"
    s, n = stats["solved"], stats["scored"]
    return f"{s}/{n} ({s / n:.1%})"


def _result(stats):
    return (
        f"{_rate(stats)} | {stats['failed']} | {stats['unscored']} | "
        f"{_duration(stats['median_solved_ns'])} | {_money(stats['cost_micros'])} |"
    )


def _overview(run):
    stats = run["overall"]
    if not stats["attempts"]:
        return ["No agent attempts recorded.", ""]
    arms = run["by_arm"]
    label = "**Overall**"
    if len(arms) == 1:
        label += " · " + next(iter(arms))
        arms = {}
    lines = [
        "| Arm | Tasks | Solved / scored | Failed | Unscored | Median solve | Cost exposure |",
        "|:--|--:|--:|--:|--:|--:|--:|",
        f"| {label} | {stats['tasks']} | {_result(stats)}",
        *[f"| {arm} | {row['tasks']} | {_result(row)}" for arm, row in arms.items()],
        "",
        f"**{_attempts(stats['attempts'])}** · {stats['tokens']:,} tokens · "
        f"{_duration(stats['elapsed_ns'])} total agent time · "
        f"{_money(stats['cost_micros'])} budget exposure",
        "",
    ]
    if stats["unscored"]:
        usage = stats["unscored_usage"]
        lines += [
            f"**Unscored** · {usage['tokens']:,} tokens · {_duration(usage['elapsed_ns'])} · "
            f"{_money(usage['cost_micros'])} included in budget exposure. "
            "Solve rates exclude unscored attempts.",
            "",
        ]
    return lines


def _control(pair, expected):
    status = pair["status"]
    label = status.title() if status == expected else f"**{status.title()} (unexpected)**"
    return f"{label} {pair['passed']}/{pair['total'] - pair['skipped']}"


def _table(tasks, attempts, chains):
    variance = any(t["stats"]["variance"] for t in tasks)
    complete_six = sum(t["stats"]["scored"] == 6 for t in tasks)
    if chains:
        explanation = (
            "For each task, the same tests run on the untouched starter, the original fix "
            "(when available) and the final version. Only the final version should pass."
        )
        columns = ["Task", "Arm", "Untouched", "Original fix", "Final"]
    else:
        explanation = "Expect Oracle **Pass** and No-op **Fail**."
        columns = ["Task", "Arm", "Oracle", "No-op"]
    lines = [
        "### Task results",
        "",
        explanation + " Counts show passed / executed. Skips are listed below.",
        "",
    ]
    if attempts:
        columns += ["Solved / scored", "Unscored"]
        if variance:
            columns += ["p(1-p)"]
        if complete_six:
            columns += ["Difficulty"]
    lines += ["| " + " | ".join(columns) + " |", "|:--" * len(columns) + "|"]
    for i, task in enumerate(tasks, 1):
        row = [f"{i}. `{task['origin']}`", task["arm"]]
        oracle = _control(task["oracle"], "pass")
        noop = _control(task["noop"], "fail")
        if chains:
            first = _control(task["chain"]["first"], "fail") if "chain" in task else "n/a"
            row += [noop, first, oracle]
        else:
            row += [oracle, noop]
        stats = task["stats"]
        if attempts:
            row += [_rate(stats), str(stats["unscored"])]
            if variance:
                value = stats["variance"]
                row.append(f"{value['numerator'] / value['denominator']:.3f}" if value else "n/a")
            if complete_six:
                row.append(_DIFFICULTY[stats["solved"]] if stats["scored"] == 6 else "n/a")
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")
    if attempts:
        note = "Small samples. Solve rates describe these attempts only."
        if variance:
            note += " Empirical population variance requires every planned draw to be scored."
        if complete_six:
            even = sum(t["stats"]["solved"] == t["stats"]["failed"] == 3 for t in tasks)
            lines += [
                f"Among tasks with six scored attempts, **{even} of {complete_six}** recorded "
                "3 solves and 3 failures. Difficulty labels are preliminary. "
                "Check that failures reflect requirements in the public request.",
                "",
            ]
        lines += [note, ""]
    return lines


def _prompt(text):
    # One HTML block keeps prompts literal, including list markers and code fences.
    # Escape command syntax, mentions and links even in the Markdown source.
    escaped = html.escape(text, quote=False).translate(
        {ord(c): f"&#{ord(c)};" for c in "@:[]|`~$#*"}
    )
    escaped = re.sub(r"(?i)(www)\.", r"\1&#46;", escaped)
    escaped = "<br>".join(escaped.splitlines())
    if len(escaped.encode()) > 32_000:
        escaped = escaped[:7500] + "… (full request in the public artifact)"
    return f"<blockquote><code>{escaped}</code></blockquote>"


def _details(task, number, attempts, single):
    stats = task["stats"]
    title = f"{number}. {html.escape(task['origin'])} · {task['id'][:12]}"
    if attempts:
        title += f" · {stats['attempts']}/{_attempts(attempts)}"
        if stats["scored"] < attempts:
            title += " · Incomplete"
    lines = [
        "<details open>" if single else "<details>",
        f"<summary>{title}</summary>",
        "",
        _prompt(task["prompt"]),
        "",
    ]
    if "chain" in task:
        chain = task["chain"]
        early, late = chain["early_fixed"], chain["late_failures"]
        lines += [
            f"**{chain['changes']} changes** · {_SIGNALS[chain['signal']]}. "
            f"The original fix resolved {early} earlier failure{'s' if early != 1 else ''} "
            f"but failed {late} later check{'s' if late != 1 else ''}.",
            "",
        ]
        controls = (
            ("Untouched", task["noop"]),
            ("Original fix", chain["first"]),
            ("Final", task["oracle"]),
        )
    else:
        controls = (("Oracle", task["oracle"]), ("No-op", task["noop"]))
    for name, pair in controls:
        lines.append(
            f"- **{name}** · {pair['status'].title()} · {pair['passed']:,} passed, "
            f"{pair['failed']:,} failed, {pair['skipped']:,} skipped · "
            f"{_duration(pair['elapsed_ns'])}"
        )
    if task["draws"]:
        lines += [
            "",
            "| Attempt | Outcome | Tests passed | Time | Changed files | Tokens | Cost exposure |",
            "|:--|:--|--:|--:|--:|--:|--:|",
        ]
        for i, draw in enumerate(task["draws"], 1):
            grade = draw["grade"]
            tests = f"{grade['passed']}/{grade['total'] - grade['skipped']}" if grade else "n/a"
            label = f"**{draw['status'].title()}**"
            if draw["status"] != "solved":
                label += f" `{draw['reason']}`"
            lines.append(
                f"| {i}/{attempts} | {label} | {tests} | {_duration(draw['elapsed_ns'])} | "
                f"{draw['changed']} | {draw['tokens']:,} | {_money(draw['cost_micros'])} |"
            )
    return [*lines, "", "</details>", ""]


def markdown(run: dict) -> str:
    """Render the same projection in a GitHub Actions step summary."""
    data = public(run)
    tasks, attempts = data["tasks"], data["attempts"]
    chains = sum("chain" in task for task in tasks)
    edition = "H11" if not chains else "H12" if chains == len(tasks) else "H11 + H12"
    mode = "API" if data["mode"] == "api" else data["mode"].title()
    lines = [
        f"## {edition} · {mode} diagnostic",
        "",
        f"**Tasks selected** {len(tasks)} of {data['count']} · {data['scanned']:,} scanned · "
        f"{sum(data['rejected'].values()):,} rejected",
        "",
    ]
    if attempts:
        lines += [
            f"`{data['model']}` · {_attempts(attempts)} per task · {data['seconds']:,}s each · "
            f"{_money(data['budget_micros'])} budget",
            "",
        ]
    if data["rejected"]:
        reasons = sorted(data["rejected"].items(), key=lambda item: -item[1])
        entries = [f"`{key}` × {value}" for key, value in reasons[:8]]
        if len(reasons) > 8:
            entries.append(f"{len(reasons) - 8} more reasons in the artifact")
        lines += ["Rejected · " + " · ".join(entries), ""]
    if not tasks:
        lines.append("No tasks selected.")
    else:
        lines += _overview(data)
        lines += _table(tasks, attempts, chains)
        lines += ["### Requests and attempts", ""]
        for i, task in enumerate(tasks, 1):
            lines += _details(task, i, attempts, len(tasks) == 1)
    return "\n".join(lines).rstrip() + "\n"
