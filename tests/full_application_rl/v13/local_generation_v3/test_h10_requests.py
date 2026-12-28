import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject
from experiments.full_application_rl.v13.local_generation_v3 import h10_requests as requests


def test_local_links_ignore_cross_project_mentions():
    assert requests.numbers(
        "Merge pull request #127 from org/topic\nfixes #123; Owner/X#777 (#127)\n#0 #2x"
    ) == [127, 123]
    assert requests.numbers("".join(" #" + str(n) for n in range(1, 20))) == [1, 2, 3]


def test_pull_request_and_linked_issue_replay_and_integrity():
    hits = []

    def read(origin, number):
        hits.append((origin, number))
        return dict(
            kind="pr" if number == 4 else "issue",
            number=number,
            title="a",
            body="closes #7" if number == 4 else "public prose",
        )

    packet = requests.snapshot("abc/lib", "request #4", read)
    assert hits == [("abc/lib", 4), ("abc/lib", 7)]
    assert [x["number"] for x in requests.verified(packet, "abc/lib", "request #4")] == [4, 7]
    with pytest.raises(Reject):
        requests.verified(packet, "abc/lib", "request #3")
    packet["records"][0]["body"] = "changed"
    with pytest.raises(Reject):
        requests.verified(packet, "abc/lib", "request #4")


def test_unavailable_preserved_but_cross_repo_and_wrong_number_rejected():
    def fail(*a):
        raise OSError

    packet = requests.snapshot("a/b", "see #42", fail)
    assert packet["losses"] and not packet["records"]
    assert not requests.verified(packet, "a/b", "see #42")
    for name in ("a/b?", "../x", "a/b/../../", "a/-"):
        with pytest.raises(Reject):
            requests.snapshot(name, "#1", fail)
    with pytest.raises(Reject):
        requests.snapshot(
            "a/b", "see #42", lambda *_: dict(kind="issue", number=3, title="t", body="b")
        )
