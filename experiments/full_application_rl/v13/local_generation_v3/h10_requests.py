"""Linked public GitHub material. A record is data, never executable instructions."""

import base64
import json
import re
import subprocess

from . import digest, require
from .h9_history import identity

_OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")
_LINK = re.compile(r"(?<![\w./-])#([1-9][0-9]{0,8})(?!\w)")


def numbers(message):
    return list(dict.fromkeys(map(int, _LINK.findall(message))))[:3]


def github(origin, number):
    require(
        _OWNER.fullmatch(origin) and type(number) is int and 0 < number < 10**9, "invalid request"
    )
    path = f"/repos/{origin}/issues/{number}"
    # Limit the fields before they leave gh. Never load comments, diffs, or URLs from prose.
    query = """{number,title,body:(.body // "" | .[0:16000]),
             kind:(if .pull_request then "pr" else "issue" end),repo:.repository_url}|@base64"""
    raw = subprocess.run(
        ["gh-axi", "api", path, "--jq", query, "--full"],
        capture_output=True,
        timeout=18,
        check=True,
    ).stdout.strip()
    if len(raw) > 150_000:
        raise OSError("oversized response")
    try:
        data = json.loads(base64.b64decode(raw, validate=True))
    except ValueError as err:
        raise OSError("malformed response") from err
    if (
        not isinstance(data, dict)
        or str(data.pop("repo", "")).casefold()
        != ("https://api.github.com/repos/" + origin).casefold()
    ):
        raise OSError("unverified repository")
    return data


def _check(item, number):
    require(
        type(item) is dict
        and item.keys() == {"kind", "number", "title", "body"}
        and item["kind"] in ("pr", "issue")
        and type(item["number"]) is int
        and item["number"] == number
        and type(item["title"]) is str
        and 0 < len(item["title"]) <= 1024
        and type(item["body"]) is str
        and len(item["body"]) <= 16000,
        "invalid linked record",
    )


def snapshot(origin, message, read=github):
    require(_OWNER.fullmatch(origin), "invalid repository")
    todo = numbers(message)
    roots = set(todo)
    records = []
    losses = []
    for number in todo:
        try:
            item = read(origin, number)
        except (OSError, subprocess.SubprocessError) as exc:
            losses.append(dict(number=number, reason=type(exc).__name__))
            continue
        _check(item, number)
        records.append(item)
        if item["kind"] == "pr" and number in roots:
            for linked in numbers(item["body"]):
                if linked not in todo and len(todo) < 5:
                    todo.append(linked)
    data = dict(origin=origin, message=digest(message.encode()), records=records, losses=losses)
    return dict(data, id=identity("h10/public-request", data))


def verified(packet, origin, message):
    data = {k: v for k, v in packet.items() if k != "id"}
    require(
        packet.get("id") == identity("h10/public-request", data)
        and data.get("origin") == origin
        and data.get("message") == digest(message.encode()),
        "request binding drift",
    )
    rows = data["records"]
    todo = numbers(message)
    roots = set(todo)
    for r in rows:
        _check(r, r.get("number"))
        require(r["number"] in todo, "unlinked record")
        if r["kind"] == "pr" and r["number"] in roots:
            for n in numbers(r["body"]):
                if n not in todo and len(todo) < 5:
                    todo.append(n)
    seen = [x["number"] for x in rows + data["losses"]]
    require(sorted(seen) == sorted(todo), "link coverage")
    return rows
