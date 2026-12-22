"""Four deterministic controls. Each call sees a single local observation only."""

POLICIES = ("global", "counts", "aligned", "oracle")


def _bits(view):
    """Bit zero is the newest global slot, regardless of which worker owns it."""
    return sum(
        1 << (view["size"] - e["seq"])
        for e in view["events"]
        if e["timeout"] and view["size"] - e["seq"] < 20
    )


def _recent(view, width):
    return sum(e["timeout"] for e in view["events"] if e["seq"] > view["size"] - width)


def _message(policy, view):
    if view["role"] == "A":
        return ""
    if policy == "counts":
        return f"{sum(e['timeout'] for e in view['events']):05d}"
    if policy == "aligned":
        return f"{_bits(view):05x}"
    if policy == "oracle":
        # The rule needs just two saturated counts. 4 x 5 states fit in one ASCII byte.
        return chr(65 + 5 * _recent(view, 3) + min(4, _recent(view, 20)))
    raise ValueError("Global baseline requires the solo environment")


def _stop(policy, view):
    inbox = view["inbox"].values()
    full = view["size"] >= 20
    if policy == "global":
        events = view["events"]
        return all(e["timeout"] for e in events[-3:]) or (
            full and sum(e["timeout"] for e in events[-20:]) >= 4
        )
    if policy == "counts":
        # Conservative bound. Unknown peer positions could fill any locally unseen slot.
        unknown_timeouts = sum(int(m) for m in inbox)

        def upper(width):
            local = [e for e in view["events"] if e["seq"] > view["size"] - width]
            return sum(e["timeout"] for e in local) + min(unknown_timeouts, width - len(local))

        return upper(3) >= 3 or (full and upper(20) >= 4)
    if policy == "aligned":
        bits = _bits(view)
        for msg in inbox:
            bits |= int(msg, 16)
        return bits & 7 == 7 or (full and bits.bit_count() >= 4)
    counts = [divmod(ord(m) - 65, 5) for m in inbox]
    burst = _recent(view, 3) + sum(x for x, _ in counts)
    window = _recent(view, 20) + sum(y for _, y in counts)
    return burst >= 3 or (full and window >= 4)


def act(policy, view):
    """One observation to one JSON action. No hidden case, seed, or answer input."""
    if policy not in POLICIES:
        raise ValueError("Unknown policy")
    if view["phase"] == "report":
        return dict(
            action="report",
            message=_message(policy, view),
            quarantine=[e["job"] for e in view["events"] if e["timeout"]],
        )
    return {"action": "halt" if _stop(policy, view) else "continue"}
