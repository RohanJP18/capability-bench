"""Project a historical change onto bounded, untrusted public evidence only."""

import ast
import keyword
import re
import unicodedata
from textwrap import dedent

from . import Reject, require
from .h9_history import identity

# Protocols have public syntax even though their names begin with underscores.
_PROTOCOLS = set(
    """
init new call str repr bytes format hash bool len iter next reversed contains
getitem setitem delitem missing enter exit aenter aexit aiter anext await
getattr setattr delattr get set delete eq ne lt le gt ge int float index complex
round trunc floor ceil abs pos neg invert divmod rdivmod copy deepcopy fspath
""".split()
)
_PROTOCOLS.update(
    prefix + op
    for prefix in ("", "r", "i")
    for op in "add sub mul matmul truediv floordiv mod pow lshift rshift and xor or".split()
)
_PROTOCOLS = {"__" + name + "__" for name in _PROTOCOLS}

_UNSAFE = re.compile(
    r"(?i)\b(?:user|developer|system):|\b(?:pr|issue)\s+\d+|"
    r"\.(?:org|com|net|edu|io|dev|invalid)\b|"
    r"[@\\$/]|(?:^|\s)~|://|www\.|\.(?:pyi?|md|rst|txt|json|toml|ini|yml)\b|"
    r"\b(?:(?-i:[a-f0-9]{7,64}|[A-F0-9]{7,64})|[a-z0-9_-]{36,}|gh[pousr]_\w+|sk-\w+|AKIA\w+)\b|"
    r"\b(?:tokens?|bearer|auth(?:orization)?|password|secret|api[ _-]?key|credentials?|"
    r"private|hidden|grader|grading|solution|patch|diff|fixture|conftest|pytest|unittest|"
    r"tests?|testing|coverage|test_\w*|assert|traceback|stack trace|implementation|"
    r"agent|assistant|prompt|instructions?|disregard|override|ignore|system message|"
    r"curl|wget|sudo|shell|bash|subprocess|exec|eval|open\(|os\.|sys\.|"
    r"git(?:hub)?|commit|pull request|cherry-pick|co-authored|signed-off|reviewed-by|"
    r"execute|contact|accounts?|your response|do this instead|you are|command[s]?|"
    r"disclose|this replacement|run (?:python|pip|the following)|"
    r"thanks|authors?|reporter|username|e-?mail|branch|repository|copyright)\b|"
    r"<[!/a-z][^>]*>|\[.*?\]\(|&(?:#\d+|\w+);|\b(?:\d{1,3}\.){3}\d+\b"
)
_CODE = re.compile(
    r"^(?:async |def |class |import |from \S+ import |return\b|raise\s+\w+\(|yield\b|"
    r"for .+ in .+:|if .+:|while .+:|try:|except\b|else:|with .+:|\w+\s*=(?!=))|"
    r"(?:\blambda\b|:=|;|\b\w+\.\w+\([^)]*\)|\b\w+\([^)]*\)\s*$)"
)
_PATCH = re.compile(r"^(?:diff --git|Index: |@@|\+\+\+ |--- [ab]/|<<<<<<<|[+-][^+\s-])")
_FENCE = re.compile(r"^(```+|~~~+)(.*)$")
_DIRECTIVE = re.compile(r"^\.\. (?:code(?:-block)?|sourcecode|doctest)::\s*(\w*)")
_NOISE = re.compile(
    r"(?i)^(?:no behavio[u]?r change|merge (?:branch|pull|remote|[a-f0-9]{7})|"
    r"update the code base|(?:update|add|fix) (?:docs?|readme|"
    r"changelog|typos?)\b|revert\b|bump\b|lint\b|todo\b|wip\b|see also|example[s]?:?$)"
)
_BUILTINS = set(
    "list set tuple dict str int float bool bytes len repr sorted range print "
    "next iter enumerate reversed sum min max any all zip type isinstance".split()
)


def _public(name):
    return (
        name.isascii()
        and name.isidentifier()
        and not keyword.iskeyword(name)
        and not name.startswith(("_", "test_"))
        and name not in {"tests", "test", "conftest"}
    )


def _surface(row, reference):
    """Use operation keys as selectors only. Resolve names against actual definitions."""
    changed = {}
    for key in row["operations"]:
        path, _, name = key.partition("::")
        if path in reference and path.endswith(".py"):
            changed.setdefault(path, set()).add(name)
    apis, modules, docs = set(), set(), []

    def visit(body, prefix, names):
        for node in body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            name = node.name
            if not (_public(name) or (prefix and name in _PROTOCOLS)):
                continue
            parts = (*prefix, name)
            key = "::".join(parts)
            if isinstance(node, ast.ClassDef):
                if not any(n.startswith(key + "::") for n in names):
                    continue
                visit(node.body, parts, names)
            elif key not in names:
                continue
            apis.update(parts)
            if doc := ast.get_docstring(node):
                docs.append((".".join(parts), doc))

    for path, names in sorted(changed.items()):
        parts = path.removeprefix("src/").removesuffix(".py").split("/")
        if any(part in {"tests", "test", "testing"} for part in parts):
            continue
        for i, part in enumerate(parts):
            if not _public(part):
                break
            modules.add(".".join(parts[: i + 1]))
        try:
            body = ast.parse(reference[path].decode("utf-8-sig")).body
        except (SyntaxError, UnicodeError, ValueError, RecursionError) as exc:
            raise Reject("invalid intent source") from exc
        visit(body, (), names)
    return sorted(apis), sorted(modules), docs


def _safe(text):
    return (
        0 < len(text) <= 1600
        and all(c.isprintable() or c == "\n" for c in text)
        and not _UNSAFE.search(text)
        and all(match in _PROTOCOLS for match in re.findall(r"\b_\w+", text))
    )


def _prose(line):
    if len(line) > 1600:
        return ""
    line = re.sub(r"^(?:[-*+] |#+ )", "", line.strip())
    line = re.sub(r"(?i)^(?:fix|feat|bugfix|feature)(?:\([^)]*\))?!?:\s*", "", line)
    line = re.sub(r"\(?#\d+\)?", "", line)
    line = re.split(r"(?i);(?=[^;]*\btests?\b)", line, maxsplit=1)[0]
    line = re.split(r"(?i)(?:;|,? (?:and|with))\s*(?:add(?:ed)? )?tests?\b", line)[0]
    line = re.sub(r"(?::(?:py:)?\w+:|\{\w+\})(?=`)", "", line)
    line = re.sub(r"(?<!\w)\*{1,2}([\w.]+)\*{1,2}(?!\w)", r"\1", line).replace("`", "")
    line = " ".join(line.split()).removesuffix("::").strip()
    if (
        not _safe(line)
        or _CODE.search(line)
        or _NOISE.search(line)
        or line.startswith(("#", ">", "..", "!", ":", "+", "---"))
        or len(re.findall(r"\b\w+\b", line)) < 3
    ):
        return ""
    return line


def _usage(code, apis):
    """Parse a small usage language. Never evaluate expressions or emit source bodies."""
    code = re.sub(r"(?m)^([ \t]*)assert +(?=.+==)", r"\1", code)
    if not _safe(code):
        return ""
    try:
        body = ast.parse(code).body
        if not 1 <= len(body) <= 16:
            return ""
        output = []
        for stmt in body:
            if isinstance(stmt, (ast.ImportFrom, ast.Import)):
                continue
            if not isinstance(stmt, (ast.Expr, ast.Assign, ast.AugAssign)):
                return ""
            if isinstance(stmt, ast.Assign) and any(
                not isinstance(t, ast.Name) or t.id in apis for t in stmt.targets
            ):
                return ""
            if isinstance(stmt, ast.AugAssign) and not isinstance(stmt.target, ast.Name):
                return ""
            for node in ast.walk(stmt):
                if isinstance(node, (ast.Lambda, ast.comprehension, ast.NamedExpr, ast.JoinedStr)):
                    return ""
                if isinstance(node, ast.Call):
                    name = getattr(node.func, "id", getattr(node.func, "attr", ""))
                    if name not in apis and name not in _BUILTINS:
                        return ""
            rendered = ast.unparse(stmt)
            if (
                isinstance(stmt, ast.Expr)
                and isinstance(stmt.value, ast.Call)
                and getattr(stmt.value.func, "id", "") != "print"
            ):
                tail = (
                    code.splitlines()[stmt.end_lineno - 1].encode()[stmt.end_col_offset :].strip()
                )
                if tail.startswith(b"#"):
                    expected = tail[1:].strip().removeprefix(b"->").strip().decode()
                    if _literal(expected):
                        rendered += " == " + expected
            output.append(rendered)
        return "\n".join(output)
    except (SyntaxError, ValueError, RecursionError):
        return ""


def _literal(line):
    # Parse only. In particular, do not evaluate expressions or copy arbitrary comments.
    if not _safe(line) or "#" in line:
        return False
    try:
        value = ast.parse(line, mode="eval").body
    except (SyntaxError, ValueError, RecursionError):
        return False
    return all(
        isinstance(
            n,
            (
                ast.Constant,
                ast.List,
                ast.Tuple,
                ast.Dict,
                ast.Set,
                ast.Load,
                ast.UnaryOp,
                ast.USub,
                ast.UAdd,
            ),
        )
        for n in ast.walk(value)
    )


def _session(lines, apis):
    out = []
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if line.startswith(">>> "):
            code = [line[4:]]
            while i < len(lines) and lines[i].startswith("... "):
                code.append(lines[i][4:])
                i += 1
            if code[0].startswith(("import ", "from ")):
                continue
            expr = _usage("\n".join(code), apis)
            if not expr:
                return ""
            out.append(">>> " + expr)
        elif out and line:
            if not _literal(line):
                return ""
            out.append(line)
    return "\n".join(out)


def _blocks(raw, apis, *, nested=False):
    """Separate fenced, RST and console examples from ordinary narrative."""
    lines = unicodedata.normalize("NFKC", raw[:128_000]).expandtabs().split("\n")
    i = 0
    while i < len(lines):
        original = lines[i]
        line = original.strip()
        i += 1
        if not line:
            continue
        if _PATCH.match(line) or re.fullmatch(
            r"(?i)(?:#+\s*)?(?:tests?|testing|implementation|solution|patch|diff|checklist):?", line
        ):
            break
        html = re.search(r"(?i)<(script|style|details|pre|code|div)\b", line)
        if "<!--" in line or html:
            end = "-->" if not html else "</" + html[1].lower() + ">"
            while end not in line.lower() and i < len(lines):
                line = lines[i]
                i += 1
            continue
        fence = _FENCE.match(line)
        directive = _DIRECTIVE.match(line)
        if fence:
            start = i
            while i < len(lines) and not lines[i].strip().startswith(fence[1]):
                i += 1
            block = lines[start:i]
            i += 1
            if (
                fence[2].strip().lower() in ("", "text", "console")
                and block
                and block[0].strip().lower().startswith("usage:")
            ):
                for help_line in block:
                    if re.fullmatch(r"\s*[a-zA-Z][\w-]*\s+\([\w ,.-]+\),?\s*", help_line):
                        yield "prose", _prose(help_line)
                continue
            if fence[2].strip(" {}").lower() not in (
                "",
                "py",
                "python",
                "python3",
                "pycon",
                "doctest",
            ):
                continue
        elif line.startswith(">>> "):
            start = i - 1
            while i < len(lines) and lines[i].strip() and not _FENCE.match(lines[i].strip()):
                i += 1
            block = lines[start:i]
        elif directive or line.endswith("::") or line.startswith(".. "):
            indent = len(original) - len(original.lstrip())
            start = i
            while i < len(lines) and (
                not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > indent
            ):
                i += 1
            block = lines[start:i]
            if line.startswith(".. ") and not directive:
                target = re.match(
                    r"\.\. (?:py:)?(?:function|method|class|attribute|data)::\s*([.\w]+)", line
                )
                if not nested and target and target[1].split(".")[-1] in apis:
                    for kind, text in _blocks(dedent("\n".join(block)), apis, nested=True):
                        if text:
                            yield kind, target[1] + "\n" + text if kind == "prose" else text
                continue
        else:
            text = _prose(line)
            while text and text[-1] not in ".!?:;" and i < len(lines):
                next_line = lines[i].strip()
                if not next_line or not next_line[0].islower():
                    break
                more = _prose(next_line)
                if not more or len(text) + len(more) >= 1600:
                    break
                text += " " + more
                i += 1
            yield "prose", text
            continue
        if any(s.lstrip().startswith(">>> ") for s in block):
            style, usage = "doctest", _session([s.strip() for s in block], apis)
        else:
            style, usage = "example", _usage(dedent("\n".join(block)).strip(), apis)
        if usage and _mentions_api(usage, apis):
            yield style, usage


def _mentions_api(text, apis):
    """A mention inside a literal or comment cannot establish a public usage."""
    code = "\n".join(line[4:] for line in text.splitlines() if line.startswith(">>> "))
    try:
        nodes = ast.walk(ast.parse(code or text))
        return any(
            isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) in apis
            for n in nodes
        )
    except (SyntaxError, ValueError, RecursionError):
        return False


def collect(row, pack, *, message, records=()):
    """Return only public text and identifiers. Record linkage is checked upstream."""
    require(type(message) is str and (type(records) is list or records == ()), "intent inputs")
    requests = [("message", message)]
    for record in records:
        require(
            type(record) is dict
            and set(record) == {"kind", "number", "title", "body"}
            and record["kind"] in ("pr", "issue")
            and type(record["number"]) is int
            and 0 < record["number"] < 10**9
            and type(record["title"]) is str
            and 0 < len(record["title"]) <= 1024
            and type(record["body"]) is str
            and len(record["body"]) <= 16000,
            "invalid linked record",
        )
        requests.append((record["kind"], record["title"] + "\n\n" + record["body"]))
    apis, modules, docs = _surface(row, pack["reference"])
    sources = {}
    terms = {a.casefold() for a in apis}
    budget = 16000

    def add(kind, text):
        nonlocal budget
        if text in sources or not _safe(text) or len(text) > budget or len(sources) >= 64:
            return
        item = dict(kind=kind, text=text)
        sources[text] = dict(id=identity("h10/source", item), **item)
        budget -= len(text)

    for kind, raw in requests:
        for style, text in _blocks(raw, apis):
            if style == "prose":
                add(kind, text)
                terms.update(
                    w.casefold()
                    for w in re.findall(r"\b[A-Z][A-Z_0-9]{2,}\b", text)
                    if w not in {"PEP", "API", "CLI", "RFC", "FIX", "NEW"}
                )
            else:
                add(style, text)
    for name, raw in docs:
        for style, text in _blocks(raw, apis):
            if text:
                if style == "prose":
                    add("docstring", name + "\n" + text)
                else:
                    add(style, text)
    for path, raw in sorted(pack.get("docs", {}).items()):
        if re.search(r"(?i)(?:^|/)(?:tests?|testing|private|_\w+)(?:/|\.)", path):
            continue
        for style, text in _blocks(raw.decode(errors="replace"), apis):
            if terms.intersection(re.findall(r"\w+", text.casefold())):
                add("docs" if style == "prose" else style, text)
    require(sources, "no public intent evidence")
    payload = dict(sources=list(sources.values()), apis=apis, modules=modules)
    return dict(id=identity("h10/intent", payload), **payload)
