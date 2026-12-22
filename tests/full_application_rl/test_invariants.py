from copy import deepcopy

import pytest

from experiments.full_application_rl import invariants as iv


@pytest.mark.parametrize("family", iv.f.SPLITS)
def test_rejects_wrong_key(family):
    t = iv.f.get(family, 8)
    assert iv.verify(t)["checked"] == len(t["cases"])
    a = deepcopy(t["expected"][0])
    match family:
        case "scheduling":
            a["plan"][0][3] += 1
        case "inventory":
            a["stock"][0][1] += 1
        case "workflow":
            a["stock"]["ink"] += 1
        case "reconciliation":
            a[-1][-1] += 1
        case "pipeline":
            a[1] += 1
        case "cache":
            a[2][0][2] = 0
    with pytest.raises(ValueError):
        iv.balance(family, t["cases"][0], a, t["semantic"])


def test_shift():
    t = iv.f.get("scheduling", 7)
    a = deepcopy(t["expected"][0])
    a["plan"][0][2] -= 1
    a["plan"][0][3] -= 1
    with pytest.raises(ValueError):
        iv.balance("scheduling", t["cases"][0], a, t["semantic"])
