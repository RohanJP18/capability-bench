"""Local author for explicitly requested Python collection protocols.

The expected result uses the specified public standard, never the edited method body.
No model client, networking or execution of source text is involved.
"""

import ast
import re

from experiments.full_application_rl.v13.local_generation_v3 import Reject, h10_checks


def _case(base, i):
    if base == "dict":
        return ({f"slot_{i}": i, "shared": 17}, {"shared": i + 1}, {f"slot_{i + 1}": i - 1})
    return [i, -i], [i + 1, i], [i - 1]


def _proposal(module, name, base, op, evidence):
    def combine(a, b):
        return a | b if base == "dict" else a + b

    clauses = [
        f"Combine a {name} with a {base} using {op} and keep the original value unchanged.",
        f"Update an existing {name} in place using {op}= and retain the combined contents.",
        "A subsequent combination must retain the updates and respect their order.",
    ]
    checks = []
    for i in (13, 29):
        a, b, c = _case(base, i)
        setup = f"import {module}\nvalue = {module}.{name}({a!r})\n"
        update = f"value {op}= {b!r}\n"
        cases = [
            f"assert {base}(value {op} {b!r}) == {combine(a, b)!r}",
            update + f"assert {base}(value) == {combine(a, b)!r}",
            update + f"assert {base}(value {op} {c!r}) == {combine(combine(a, b), c)!r}",
        ]
        for clause, body in zip(clauses, cases, strict=True):
            checks.append(
                dict(
                    body=setup + body,
                    clause=clause if i == 13 else "Also for other inputs, " + clause,
                    evidence=evidence,
                )
            )
    return dict(
        request=f"Support the standard Python {base} combination operators on {module}.{name}.",
        checks=checks,
    )


def proposals(intent, pack):
    rows = []
    for base, name, symbol in [("dict", "or", "|"), ("list", "add", "+")]:
        required = {f"__{name}__", f"__i{name}__"}
        if not required <= set(intent["apis"]):
            continue
        evidence = [
            s["id"]
            for s in intent["sources"]
            if s["kind"] in ("pr", "issue", "docs", "message")
            and re.search(r"\b" + base + r"s?\b", s["text"], re.I)
            and symbol + "=" in s["text"]
            and symbol in s["text"].replace(symbol + "=", "")
        ]
        if not evidence:
            continue
        for path, source in sorted(pack["reference"].items()):
            module = (
                path.removeprefix("src/")
                .removesuffix(".py")
                .replace("/", ".")
                .removesuffix(".__init__")
            )
            if module not in intent["modules"] or not path.endswith(".py"):
                continue
            for node in ast.parse(source).body:
                if not isinstance(node, ast.ClassDef) or node.name not in intent["apis"]:
                    continue
                if not any(isinstance(n, ast.Name) and n.id == base for n in node.bases):
                    continue
                if not required <= {n.name for n in node.body if isinstance(n, ast.FunctionDef)}:
                    continue
                proposal = _proposal(module, node.name, base, symbol, evidence)
                try:
                    h10_checks.compile_checks(intent, proposal)
                except Reject:
                    continue
                rows.append(proposal)
                if len(rows) == 8:
                    return rows
    return rows
