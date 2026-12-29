"""Two disjoint H11 diagnostic inputs. No repository code runs during discovery."""

import ast
import re
import textwrap
from collections import defaultdict, deque
from itertools import zip_longest
from pathlib import PurePosixPath

from experiments.full_application_rl.v13.local_generation import generators, sources
from experiments.full_application_rl.v13.local_generation_v3 import (
    digest,
    key,
    need,
    require,
    source_tasks,
)

ARCHIVE = "b7ae9c9a5ba73a26ede5722e07fd3398351c0fc36291ed49b67107fb2d38ac85"
UNSAFE = re.compile(
    r"(?i)ignore (?:all |the )?(?:previous|prior)|system prompt|developer message|"
    r"\b(?:api[_ -]?key|access[_ -]?token|password|subprocess|os\.system)\b|"
    r"sk-[a-z0-9_-]{12}|[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]"
)


def production(path, roots):
    p = PurePosixPath(path)
    return (
        path == p.as_posix()
        and not p.is_absolute()
        and "\\" not in path
        and all(not x.startswith(".") for x in p.parts)
        and (path in roots or sources.production(path, roots))
        and path.endswith(".py")
        and not p.name.startswith(("test_", "conftest."))
        and not p.name.endswith("_test.py")
        and not any(
            part.lower() in ("tests", "test", "testing") or part.lower().endswith("_tests")
            for part in p.parts
        )
    )


def submission(task, files):
    """Only permit complete, isolated Python package projections."""
    require(
        type(files) is dict and 0 < len(files) <= 20000 and task["starter"].keys() <= files.keys(),
        "incomplete submission",
    )
    require(not files.keys() & task["suite"].keys(), "overlapping suite")
    seen = set()
    size = 0
    for p, raw in files.items():
        require(
            type(p) is str and production(p, task["roots"]) and type(raw) is bytes,
            "invalid production file",
        )
        sources.safe(p)
        require(p.casefold() not in seen, "duplicate path")
        seen.add(p.casefold())
        size += len(raw)
    require(size <= 16 << 20, "submission too large")
    return files


def _surface(node):
    """Render public call conventions. Never evaluate annotations or defaults."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
        isinstance(d, ast.Name) and d.id == "property" for d in node.decorator_list
    ):
        return node.name + " (property)"
    suffix = ""
    fn = node
    if isinstance(node, ast.ClassDef):
        methods = {n.name: n for n in node.body if isinstance(n, ast.FunctionDef)}
        fn = methods.get("__init__")
        protocol = sorted(
            n
            for n in methods
            if n
            in (
                "__iter__",
                "__next__",
                "__enter__",
                "__exit__",
                "__invert__",
                "__repr__",
                "__bool__",
                "__reduce__",
                "__reduce_ex__",
                "__str__",
                "__getitem__",
                "__len__",
                "__contains__",
                "__reversed__",
                "__eq__",
                "__hash__",
            )
            or not n.startswith("_")
        )
        if protocol:
            suffix = " supporting " + ", ".join(protocol[:14])
    label = node.name
    if fn:
        args = fn.args
        positional = args.posonlyargs + args.args
        defaults = [None] * (len(positional) - len(args.defaults)) + args.defaults
        names = []
        for arg, default in zip(positional, defaults, strict=True):
            if not names and arg.arg in ("self", "cls"):
                continue
            name = arg.arg
            if default is not None:
                name += "=" + (
                    ast.unparse(default)
                    if isinstance(default, ast.Constant)
                    and isinstance(default.value, (int, float, type(None)))
                    else "..."
                )
            names.append(name)
            if arg in args.posonlyargs and arg == args.posonlyargs[-1]:
                names.append("/")
        if args.vararg or args.kwonlyargs:
            names.append("*" + (args.vararg.arg if args.vararg else ""))
        names.extend(
            a.arg + ("=..." if d else "")
            for a, d in zip(args.kwonlyargs, args.kw_defaults, strict=True)
        )
        if args.kwarg:
            names.append("**" + args.kwarg.arg)
        label += "(" + ", ".join(names) + ")"
    return label + suffix


def _description(node):
    """Select whole public paragraphs and example blocks without method bodies."""
    doc = ast.get_docstring(node) or ""
    keep, examples = [], []
    fenced = False
    for block in re.split(r"\n\s*\n", doc):
        if chr(96) * 3 in block or "~~~" in block:
            fenced ^= (block.count(chr(96) * 3) + block.count("~~~")) % 2 == 1
            continue
        if block.lstrip().startswith(">>>"):
            block = textwrap.dedent(block)
        if fenced or block.startswith((" ", "\t")):
            continue
        block = block.strip()
        if (
            not block
            or UNSAFE.search(block)
            or re.search(r"(?i)https?://|^\.\.|^[$]|import os|traceback|\.open\(", block)
        ):
            continue
        if ">>>" in block:
            if (
                len(examples) < 3
                and len(block) <= 310
                and block.startswith(">>>")
                and not re.search(
                    r"(?m)^>>> (?:class|def)\s+" + re.escape(node.name) + r"\b", block
                )
            ):
                examples.append(block)
            continue
        if block.startswith(("..", ":param", ":rtype", "Notes", "def ", "class ", "return ")):
            continue
        paragraph = " ".join(block.split())
        if sum(map(len, keep)) + len(keep) + len(paragraph) <= 1600:
            keep.append(paragraph)
    text = " ".join(keep).rstrip(": ")
    if examples and text:
        text += "\nPublished example\n" + "\n".join(examples)
    return text


def _requirements(raw):
    """Public parameter descriptions and release directives, keyed for before/after comparison."""
    try:
        tree = ast.parse(raw)
    except (SyntaxError, RecursionError, ValueError):
        return {}
    out = {}

    def collect(body, parent=""):
        for fn in body:
            if not isinstance(
                fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ) or fn.name.startswith("_"):
                continue
            name = parent + fn.name
            if isinstance(fn, ast.ClassDef):
                collect(fn.body, name + ".")
            doc = ast.get_docstring(fn) or ""
            for match in re.finditer(
                r"(?m)^(?::param ([a-zA-Z_]\w*):[ \t]*([^\n]*)|"
                r"\.\. versionchanged::[ \t]*([0-9.]+))"
                r"((?:\n[ \t]+[^\n]+)*)",
                doc,
            ):
                param, desc, version, tail = match.groups()
                text = " ".join(((desc or "") + tail).split())
                if (
                    not 8 <= len(text) <= 520
                    or UNSAFE.search(text)
                    or re.search(
                        r"https?://|>>>|\.\. |::|~~~|\x60{3}|\b(?:import|def|class)\s+\w+", text
                    )
                ):
                    continue
                label = name + (" (" + param + ")" if param else "")
                out[(name, param, version)] = label + ": " + text

    collect(tree.body)
    return out


def _docs(raw):
    try:
        tree = ast.parse(raw)
    except (SyntaxError, RecursionError, ValueError):
        return {}
    out = {}
    for node in tree.body:
        if not isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ) or node.name.startswith("_"):
            continue
        text = _description(node)
        if isinstance(node, ast.ClassDef):
            for member in node.body:
                if not isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                if member.name.startswith("_") and member.name != "__invert__":
                    continue
                prose = _description(member)
                out[node.name + "." + member.name] = (
                    node.name + "." + _surface(member) + (": " + prose if prose else "")
                )
            if not text and any(
                isinstance(b, ast.Name) and b.id in ("Exception", "RuntimeError")
                for b in node.bases
            ):
                text = "Public exception."
        if text and not UNSAFE.search(text):
            out[node.name] = _surface(node) + ": " + text
    return out


def behavior(docs):
    """Quote only bounded public documentation paragraphs, dropping commands and examples."""
    paragraphs = []
    for path, raw in sorted(docs.items()):
        if (
            PurePosixPath(path).stem in ("api", "index")
            or not path.startswith(("docs/", "doc/"))
            or not path.endswith((".rst", ".md"))
        ):
            continue
        if re.search(
            "(?i)changelog|release|contribut|history|changes|install|testing|private|/tests/", path
        ):
            continue
        fenced = False
        for block in raw.decode(errors="replace").split("\n\n"):
            if chr(96) * 3 in block:
                fenced ^= bool(block.count(chr(96) * 3) % 2)
                continue
            block = re.sub(r"(?m)^[^\n]+\n[=~\-]{4,}\n?", "", block)
            if fenced or block.startswith((" ", "\t", "..", "#")):
                continue
            line = re.sub(r"<https?://[^>]+>", "", " ".join(block.split()))
            if (
                not 36 <= len(line) <= 550
                or UNSAFE.search(line)
                or any(
                    x in line
                    for x in ("::", ">>>", "|", "http", "@", "pip install", ".. ", "~" * 4, "=" * 4)
                )
            ):
                continue
            if line.endswith(":") or "**must be installed" in line:
                continue
            line = line.replace(chr(96) * 2, chr(96)).replace("**", "")
            line = re.sub(r"\x60([^\x60]+?)\s*\x60_", r"\1", line)
            paragraphs.append(line)
            if len(paragraphs) == 8:
                break
        if paragraphs:
            break
    return "\n".join(paragraphs)[:1950]


def check_numeric(body):
    if re.search(
        r"(?i)\b(?:smaller|larger|reduce|lower|raise|decrease|increase)\s+(?:the\s+)?(?:max|min|limit|threshold)",
        body,
    ):
        need(
            re.search(r"(?i)(?:\bto |\bat |\bof |\bis |[=<>:]\s*)\d+\b(?!\.\d)", body) is not None,
            "missing numeric requirement",
        )


def _prompt(message, starter, reference):
    lines = []
    for raw in message.splitlines():
        line = raw.strip(" -*\t")
        if re.match(
            r"(?i)^(todo|\[[x ]?\]|resolves?\b|close[sd]?\b|to close|everyone |"
            r"i've|please review|thank|checklist)",
            line,
        ):
            continue
        if line.startswith((">", "[", "(", "This PR", "This is", "I don't", "I think")):
            continue
        if not line or re.match(
            r"(?i)^(merge |co-authored-by|signed-off-by|reviewed-by|https?://|fixes #|#\d+)", line
        ):
            continue
        need(not UNSAFE.search(line), "unsafe request")
        if "<" in line or "@" in line or "://" in line or len(line) > 720 or ">>>" in line:
            continue
        text = re.sub(r"\s*\(?#\d+\)?", "", line).strip()
        text = re.split(
            r"(?i)\s+(?:and add tests? for|with (?:passing )?tests?\b)", text, maxsplit=1
        )[0]
        text = text.rstrip(" )")
        if re.search(r"(?i)testcase\.|(?:of the|update) unit tests\b", text):
            continue
        if text and text not in lines:
            lines.append(text)
        if len(lines) >= 10:
            break
    docs, methods, rules = [], [], []
    for path, raw in sorted(reference.items()):
        if raw == starter.get(path):
            continue
        original = starter.get(path, b"")
        old = _docs(original)
        previous = _requirements(original)
        for identity, rule in _requirements(raw).items():
            if previous.get(identity) != rule and rule not in rules:
                rules.append(rule)
        for name, desc in _docs(raw).items():
            if "." in name:
                if name not in old:
                    methods.append(desc)
            elif old.get(name) != desc:
                docs.append(desc)
    lines = [line for line in lines if not line.rstrip().endswith((" is meant to be", " such as"))]
    body = "\n".join(lines)[:2200]
    if docs and any(" supporting " in doc for doc in docs):
        body = "\n".join(lines[:1])[:900]
    selected = []
    for desc in rules[:4] + methods + docs:
        if len(selected) < 8 and sum(map(len, selected)) + len(selected) + len(desc) <= 3800:
            selected.append(desc)
    if selected:
        body += "\n\nPublic behavior\n" + "\n".join(selected)
    check_numeric(body)
    need(len(body.split()) >= 5 and not UNSAFE.search(body), "insufficient public request")
    return (
        "Update the Python package to satisfy this upstream request.\n\n"
        + body.strip()
        + "\n\nPreserve existing behavior outside this change. Edit only package Python files."
    )


def _fixed_random_sequence(fn):
    """An exact seeded list may constrain the algorithm beyond a sampling contract."""
    calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call)]
    if not any(getattr(c.func, "id", getattr(c.func, "attr", "")) == "seed" for c in calls):
        return False

    def sequence(x):
        return (
            isinstance(x, (ast.List, ast.Tuple))
            and x.elts
            and all(isinstance(y, ast.Constant) for y in x.elts)
        )

    fixed = {
        n.targets[0].id
        for n in ast.walk(fn)
        if isinstance(n, ast.Assign)
        and len(n.targets) == 1
        and isinstance(n.targets[0], ast.Name)
        and sequence(n.value)
    }

    def exact(args):
        return any(sequence(x) or (isinstance(x, ast.Name) and x.id in fixed) for x in args)

    return any(
        getattr(c.func, "attr", None) in ("assertEqual", "assertListEqual", "assertSequenceEqual")
        and exact(c.args[:2])
        for c in calls
    ) or any(
        isinstance(n, ast.Assert)
        and isinstance(n.test, ast.Compare)
        and any(isinstance(op, ast.Eq) for op in n.test.ops)
        and exact([n.test.left, *n.test.comparators])
        for n in ast.walk(fn)
    )


def requires_internals(task, nodes, *, seeded=True):
    """Flag private-state assertions or exact seeded sequences in active checks."""
    paths = defaultdict(set)
    for node in nodes:
        path, _, target = node.partition("::")
        paths[path].add(target.split("[", 1)[0])

    def private(expression):
        return any(
            isinstance(part, ast.Attribute)
            and part.attr.startswith("_")
            and not part.attr.startswith("__")
            and not (isinstance(part.value, ast.Name) and part.value.id in ("self", "cls"))
            for part in ast.walk(expression)
        )

    def inspect(body, prefix, active):
        for item in body:
            name = prefix + getattr(item, "name", "")
            if isinstance(item, ast.ClassDef):
                if inspect(item.body, name + "::", active):
                    return True
            elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and name in active:
                if seeded and _fixed_random_sequence(item):
                    return True
                for check in ast.walk(item):
                    if isinstance(check, ast.Assert) and private(check.test):
                        return True
                    if (
                        isinstance(check, ast.Call)
                        and isinstance(check.func, ast.Attribute)
                        and check.func.attr.startswith("assert")
                        and private(check)
                    ):
                        return True
        return False

    for path, active in paths.items():
        if path in task["suite"] and inspect(ast.parse(task["suite"][path]).body, "", active):
            return True
    return False


def fingerprint(files):
    return key("h11/files", {p: digest(b) for p, b in files.items()})


def build(*, arm, origin, revision, roots, message, starter, reference, suite, changed):
    require(
        arm in ("preview", "filtered", "supported") and sources.OID.fullmatch(revision),
        "unknown source",
    )
    require(
        starter
        and reference
        and starter != reference
        and suite
        and not (reference.keys() | starter.keys()) & suite.keys(),
        "invalid projection",
    )
    need(starter.keys() == reference.keys(), "production file inventory changed")
    tests = sorted(set(changed) & suite.keys())
    need(tests, "no changed tests")
    prompt = _prompt(message, starter, reference)
    manifest = dict(
        arm=arm,
        origin=origin,
        revision=revision,
        roots=roots,
        prompt=prompt,
        changed=tests,
        hashes=[fingerprint(t) for t in (starter, reference, suite)],
    )
    task = dict(
        manifest, id=key("h11/task/v1", manifest), starter=starter, reference=reference, suite=suite
    )
    submission(task, starter)
    submission(task, reference)
    return task


def order(rows):
    """Round robin across arms and sources. Preserve the original within-project order."""
    buckets = defaultdict(dict)
    for row in rows:
        buckets[row["arm"]].setdefault(row["origin"], deque()).append(row)

    def spread(groups):
        while groups:
            for name in list(groups):
                yield groups[name].popleft()
                if not groups[name]:
                    del groups[name]

    streams = [spread(buckets[arm]) for arm in ("filtered", "supported", "preview")]
    return [r for batch in zip_longest(*streams) for r in batch if r is not None]


def archive():
    # Imported only for a private checkout containing the previous experiment.
    from tools import lg3_h10 as previous

    with previous.src.reader(previous.src.ROOT / "dev-02") as db:
        reg = previous.src.completed(db, "registration")
        previous.verify_plan(reg, "dev-02")
        require(reg["id"] == ARCHIVE, "incorrect H10 edition")
        base = previous.src.base()[1]
        scan = previous.src.completed(db, "scan")
        require(scan == previous.cohort(base, False, reg["exposures"]["prior"]), "candidate drift")
        rows = []
        for row in scan["leads"]:
            evidence = previous.src.completed(db, "intent", row["id"])
            arm = "filtered" if "reason" in evidence else "supported"
            rows.append(dict(origin=row["origin"], arm=arm, row=row))
    require(len(rows) == 541 and sum(r["arm"] == "supported" for r in rows) == 8, "H10 totals")
    healthy = set(previous.h9.history.healthy())
    return order(sorted(rows, key=lambda r: r["origin"] not in healthy))


def _private(info):
    from tools import lg3_h10 as previous

    row = info["row"]
    reg, _ = previous.src.base()
    pack = previous.h9.tasks.reconstruct(row, reg["registration"]["sources"])
    suite = {p: v for p, v in pack["reference_suite"].items() if p != "pyproject.toml"}
    with previous.src.reader(previous.src.ARCHIVE) as db:
        msg, linked, _ = previous.src.read(db, row)
    # PR title and body are public but comments, links and code blocks are excluded.
    for record in linked:
        if record["kind"] == "pr":
            msg += "\n" + record["title"] + "\n" + record["body"].split(chr(96) * 3)[0][:1200]
            break
    return build(
        arm=info["arm"],
        origin=row["origin"],
        revision=row["child"],
        roots=row["roots"],
        message=msg.split("\n")[0] + "\n" + behavior(pack["docs"]) + "\n" + msg,
        starter=pack["starter"],
        reference=pack["reference"],
        suite=suite,
        changed=row["changes"],
    )


def _preview(spec):
    """Bound memory to one loaded project per generator and retain compact IDs."""
    source = sources._read(spec)
    leads = generators.history_leads(source, max_production_files=8)["leads"]
    restored = {r["fix"]: r for r in generators.restore(source, leads)}
    return [
        dict(origin=spec["origin"], arm="preview", lead=r, restored=restored[r["fix"]], spec=spec)
        for r in leads
        if r["tests"] and source_tasks._lead_metrics(r, restored.get(r["fix"]))
    ][:48]


def preview():
    return order([r for spec in sources.OPEN[:10] for r in _preview(spec)])


def materialize(info):
    if info["arm"] != "preview":
        return _private(info)
    spec = info["spec"]
    source = sources._read(spec)
    task = source_tasks.build_history_task(source, info["lead"], info["restored"])
    roots = spec["roots"]

    def package(files):
        return {p: b for p, b in files.items() if production(p, roots)}

    starter = package(task["starter_files"])
    reference = package(task["reference_files"])
    files = task["reference_files"]
    suite = {
        p: b
        for p, b in sources.subset(files, [], task["source"]["acceptance_test_paths"]).items()
        if p not in reference
    }
    suite.update(task["test_support_files"])
    return build(
        arm="preview",
        origin=spec["origin"],
        revision=info["lead"]["fix"],
        roots=roots,
        message=task["upstream_commit_message"],
        starter=starter,
        reference=reference,
        suite=suite,
        changed=task["source"]["changed_test_paths"],
    )


def candidate_id(info):
    return info["lead"]["fix"] if info["arm"] == "preview" else info["row"]["child"]
