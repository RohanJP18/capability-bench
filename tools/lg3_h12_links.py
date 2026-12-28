"""Optional H12 evidence from approved public origins. Treat all issue prose as data."""

import base64
import json
import re
import subprocess
import unicodedata
from datetime import datetime

from experiments.full_application_rl.v13.local_generation_v3.h11_report import visible_prompt
from tools.lg3_h11_sources import UNSAFE, sources

_SLUG = r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9][a-zA-Z0-9_.-]{0,99}"
_CLOSING = re.compile(
    r"(?:^|\(\s*|[.,;:!]\s+|\s+(?:and|or|&)\s+)(?:[-*+]\s+)?"
    r"(?:this (?:PR |pull request |patch |change )?)?"
    rf"(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)(?:\s*:\s*|\s+)"
    rf"(?:issue\s+)?(?:(?P<repo>{_SLUG})?#|https://github\.com/(?P<url>{_SLUG})/issues/)"
    r"([1-9][0-9]{0,9})(?=$|\s|[),;!]|\.(?:\s|$))",
    re.I | re.ASCII,
)
_UNTRUSTED = re.compile(
    r"@|://|www\.|<[/!a-z]|\b(?:ignore|disregard|override|instructions?|prompt|"
    r"assistant|system|developer)\b|\b(?:curl|wget|sudo|bash|eval|exec)\b|"
    r"\$[({]|\btokens?\b|\brun (?:python|pip)\b|\bkeys?\s*[:=]|(?:\d{1,3}\.){3}\d{1,3}\b",
    re.I,
)
# As in H10, project inside gh before capturing any output. The extra character
# distinguishes an oversized field from a complete input exactly at the limit.
_ISSUE = """{number,url,repository_url,private,visibility,
    repository:{private:.repository.private,visibility:.repository.visibility},
    pull_request:(if (.pull_request|type)=="object" then {} else .pull_request end),
    title:(.title[:1025]),body:(.body[:16001])}|@base64"""
_EVENTS = """map({event,id,created_at,commit_id,url,
    issue:(.issue|if .==null then null else {number,url,repository_url} end)})|@base64"""


def _approved(origin):
    # Issue endpoints may omit repository visibility. Limit authenticated reads
    # to H11's public pool and the same optional local development pins as H12.
    if any(row["origin"].lower() == origin.lower() for row in sources.H_SOURCE_POOL):
        return True
    try:
        from tools.lg3_h10_sources import catalog
    except ImportError:
        return False
    return origin in catalog()


def _github(path):
    query = _EVENTS if path.endswith("/events?per_page=100") else _ISSUE
    raw = subprocess.run(
        [
            "gh-axi",
            "api",
            path,
            "--hostname",
            "github.com",
            "-X",
            "GET",
            "--jq",
            query,
            "--full",
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=18,
        check=True,
    ).stdout.strip()
    if len(raw) > 150_000:
        raise ValueError("oversized response")
    return json.loads(base64.b64decode(raw, validate=True))


def _matches(url, expected):
    return type(url) is str and url.isascii() and url.lower() == expected.lower()


def _bound(record, origin, number):
    if type(record) is not dict:
        return False
    for meta in (record, record.get("repository", {})):
        if type(meta) is not dict or meta.get("visibility") not in (None, "public"):
            return False
        if meta.get("private") is not None and meta["private"] is not False:
            return False
    repo = f"https://api.github.com/repos/{origin}"
    return (
        _matches(record.get("repository_url"), repo)
        and (record.get("url") is None or _matches(record["url"], f"{repo}/issues/{number}"))
        and type(record.get("number")) is int
        and record["number"] == number
        and (record.get("pull_request") is None or type(record["pull_request"]) is dict)
    )


def _lines(text):
    """Ignore hidden comments, quotations, and indented or fenced examples."""
    fence = ""
    for line in re.sub(r"<!--.*?(?:-->|\Z)", "\n", text, flags=re.S).splitlines():
        stripped = line.strip()
        if fence:
            if stripped.startswith(fence) and not stripped.strip(fence[0]):
                fence = ""
        elif marker := re.match(r"(`{3,}|~{3,})", stripped):
            fence = marker[0]
        elif stripped and not line.startswith(("    ", "\t")) and not stripped.startswith(">"):
            yield stripped


def _target(record, origin):
    title, body = record.get("title"), record.get("body")
    if body is None:
        body = ""
    if type(title) is not str or type(body) is not str or len(title) > 1024 or len(body) > 16000:
        return None
    targets = set()
    for line in _lines(title + "\n" + body):
        for match in _CLOSING.finditer(re.sub(r"`[^`]*`", " ", line)):
            repo, url, number = match.groups()
            if (repo or url or origin).casefold() != origin.casefold():
                continue
            if re.match(
                rf"\s*(?:,|and\b|or\b|&)\s*(?:{_SLUG})?#[0-9]", match.string[match.end() :], re.I
            ):
                return None
            targets.add(int(number))
    return targets.pop() if len(targets) == 1 else None


def _prose(text, limit):
    if type(text) is not str or len(text) > limit or not visible_prompt(text):
        return ""
    prose = "\n".join(_lines(text))
    normalized = unicodedata.normalize("NFKC", prose)
    if UNSAFE.search(normalized) or _UNTRUSTED.search(normalized):
        return ""
    return prose


def _timeline(data, rows):
    """Preserve a verified prefix in API order. Never pair across a gap."""
    if type(rows) is not list or len(rows) > 100:
        return "invalid events"
    pending = previous = None
    seen = set()
    for row in rows:
        if type(row) is not dict or type(row.get("event")) is not str or not row["event"]:
            return "invalid event"
        kind = row["event"]
        if kind not in ("closed", "reopened"):
            continue
        if row.get("issue") is not None and not _bound(row["issue"], data["origin"], data["issue"]):
            return "unverified issue event"
        eid, stamp, commit = row.get("id"), row.get("created_at"), row.get("commit_id")
        if (
            type(eid) is not int
            or not 0 < eid < 2**63
            or eid in seen
            or type(stamp) is not str
            or not re.fullmatch(
                r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z", stamp, re.ASCII
            )
            or (
                commit is not None
                and (type(commit) is not str or not re.fullmatch(r"[a-fA-F0-9]{40}", commit))
            )
        ):
            return "invalid event"
        try:
            when = datetime.fromisoformat(stamp)
        except ValueError:
            return "invalid event time"
        if previous and when < previous:
            return "unordered events"
        url = row.get("url")
        expected = f"https://api.github.com/repos/{data['origin']}/issues/events/{eid}"
        if url is not None and not _matches(url, expected):
            return "unverified event"
        if (kind == "reopened") != (pending is not None):
            return "inconsistent events"
        seen.add(eid)
        previous = when
        event = dict(event=kind, id=eid, created_at=stamp, commit_id=commit)
        data["events"].append(event)
        if kind == "closed":
            pending = event
        else:
            data["pairs"].append(dict(closed=pending, reopened=event))
            pending = None
    return "event page full" if len(rows) == 100 else ""


def fetch(origin, issue, *, get=None):
    """Read one public issue or PR, at most one closing target, and one event page.

    Pass an approved public H11 origin. get(path) supplies decoded JSON offline.
    An incomplete result is never evidence of the absence of a reopening.
    """
    if (
        type(origin) is not str
        or not re.fullmatch(_SLUG, origin)
        or origin.lower().endswith(".git")
        or not visible_prompt(origin)
        or type(issue) is not int
        or not 0 < issue < 10**10
    ):
        raise ValueError("invalid issue request")
    data = dict(
        origin=origin,
        requested=issue,
        issue=None,
        title="",
        body="",
        events=[],
        pairs=[],
        complete=False,
        reason="",
    )
    root = f"/repos/{origin}/issues/"
    number = issue
    try:
        if get is None:
            if not _approved(origin):
                return data | dict(reason="unregistered origin")
            get = _github
        for _ in range(2):
            record = get(root + str(number))
            if not _bound(record, origin, number):
                return data | dict(reason="unverified issue")
            if record.get("pull_request") is None:
                break
            target = _target(record, origin)
            if number != issue or target is None or target == issue:
                return data | dict(reason="unresolved closing issue")
            number = target
        data["issue"] = number
        data["title"] = _prose(record.get("title"), 1024)
        body = record.get("body")
        data["body"] = _prose(body, 16000)
        reason = _timeline(data, get(f"{root}{number}/events?per_page=100"))
        if not reason and (not data["title"] or (body not in ("", None) and not data["body"])):
            reason = "issue text withheld"
    except (OSError, subprocess.SubprocessError, ValueError, RecursionError):
        reason = "events unavailable" if data["issue"] else "issue unavailable"
    return data | dict(reason=reason, complete=not reason)
