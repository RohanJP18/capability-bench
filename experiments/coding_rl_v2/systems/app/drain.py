"""Compute the last reservation interval of the retiring revision."""

DRAIN_ON_REFRESH = False


def retirement(tick, old, new):
    src, _, cpu, ram, lag = old
    if not DRAIN_ON_REFRESH and new and src == new[0]:
        return None
    if not lag:
        return None
    return tick + lag, src, cpu, ram
