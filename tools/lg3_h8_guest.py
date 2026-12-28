"""Trace real pytest calls only inside the locked V12 Docker guest."""

import io
import json
import time
import tomllib
import uuid
import zipfile
from pathlib import Path

from experiments.full_application_rl.v12 import sandbox, sources
from experiments.full_application_rl.v13.local_generation_v3 import digest, require
from tools import lg3_h_runtime

WHEELS = {
    "loguru/0.7.3": "31a33c10c8e1e10422bfd431aeb5d351c7cf7fa671e3c4df004162264b28220c",
    "simplejson/3.20.2": "3b6bb7fb96efd673eac2e4235200bfffdc2353ad12c54117e1e4e2fc485ac017",
    "python-dateutil/2.9.0.post0": (
        "a8b2bc7bffae282281c8140a97d3aa9c14da0b136dfe83f850eea9a5f7470427"
    ),
    "whatever/0.7": "4a862efbb11a88e9b162e88a59a5eb8b1e656df6c39c6e818f7902bf1d27d728",
    "pretend/1.0.9": "e389b12b7073604be67845dbe32bf8297360ad9a609b24846fe15d86e0b7dc01",
    "tomli-w/1.2.0": "188306098d013b691fcadc011abd66727d3c414c571bb01b1a174ba8c983cf90",
    "freezegun/1.5.5": "cd557f4a75cf074e84bc374249b9dd491eaeacd61376b9eb3c423282211619d2",
    "six/1.17.0": "4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274",
    "markdown-it-py/3.0.0": "355216845c60bd96232cd8d8c40e8f9765cc86f46880e43a8fd22dc1a1a8cab1",
    "mdurl/0.1.2": "84008a41e51615a49fc9966191ff91509e3c40b939176e643fd50a5c2196b8f8",
    "pygments/2.19.2": "86540386c03d588bb81d44bc3928634ff26449851e99741617ecb9037ee5ec0b",
}
CACHE = Path("results/full-application-rl/v13/local-generation-v3/h-v8/wheels")


def prepare():
    """Fetch only locked pure wheels. Nothing is installed into the host interpreter."""
    CACHE.mkdir(parents=True, mode=0o700, exist_ok=True)
    for spec, sha in WHEELS.items():
        target = CACHE / (sha + ".whl")
        if not target.exists():
            info = json.loads(sources.download("https://pypi.org/pypi/" + spec + "/json"))
            urls = [
                v["url"]
                for v in info["urls"]
                if v["filename"].endswith("none-any.whl")
                and v["digests"]["sha256"] == sha
                and v["url"].startswith("https://files.pythonhosted.org/")
            ]
            require(len(urls) == 1, "wheel unavailable")
            data = sources.download(urls[0])
            require(digest(data) == sha, "untrusted wheel")
            with target.open("xb") as f:
                f.write(data)
        wheel_files(CACHE, sha)
    return sorted(WHEELS)


def wheel_files(directory, sha):
    raw = (directory / (sha + ".whl")).read_bytes()
    require(digest(raw) == sha, "changed wheel")
    with zipfile.ZipFile(io.BytesIO(raw)) as wheel:
        result = {}
        size = 0
        for item in wheel.infolist():
            if item.is_dir():
                continue
            p = item.filename
            size += item.file_size
            require(
                sources.valid(p) and not p.endswith((".pth", ".so", ".dylib")) and size < 32 << 20,
                "unsafe wheel file",
            )
            result["_property/" + p] = wheel.read(item)
        return result


def support(files):
    deps = {}
    imports = {
        "loguru": ["loguru"],
        "simplejson": ["simplejson"],
        "whatever": ["whatever"],
        "pretend": ["pretend"],
        "tomli_w": ["tomli-w"],
        "freezegun": ["freezegun", "six"],
        "markdown_it": ["markdown-it-py", "mdurl", "pygments"],
    }
    if not any(p.startswith(("dateutil/", "src/dateutil/")) for p in files):
        imports["freezegun"].append("python-dateutil")
    for module, packages in imports.items():
        if any(
            (b"import " + module.encode() in data or b"from " + module.encode() in data)
            for p, data in files.items()
            if p.endswith(".py")
        ):
            for name, pin in WHEELS.items():
                if name.partition("/")[0] in packages:
                    deps.update(wheel_files(CACHE, pin))
    if any(
        b"import attr" in b or b"from attr" in b for p, b in files.items() if p.endswith(".py")
    ) and not any(p.startswith(("attr/", "src/attr/")) for p in files):
        deps.update(
            wheel_files(
                CACHE.parent.parent / "h-v6/work/continuation",
                lg3_h_runtime.PINS["attrs"]["sha256"],
            )
        )
    return deps


def declared_exclusions(files):
    """Preserve explicit upstream directory exclusions for pytest collection only."""
    if "pyproject.toml" not in files:
        return []
    config = tomllib.loads(files["pyproject.toml"].decode("utf8"))
    tool = config.get("tool", {})
    require(isinstance(tool, dict), "invalid upstream tool configuration")
    pytest_cfg = tool.get("pytest", {})
    require(isinstance(pytest_cfg, dict), "invalid pytest configuration")
    options = pytest_cfg.get("ini_options", {})
    require(isinstance(options, dict), "invalid pytest options")
    roots = options.get("norecursedirs", [])
    if isinstance(roots, str):
        roots = roots.split()
    require(
        isinstance(roots, list) and all(isinstance(p, str) for p in roots),
        "invalid pytest directories",
    )
    # Never forward arbitrary pytest command-line options, wildcard patterns or
    # executable configuration. All files stay in the guest for imports.
    found = set()
    for path in roots:
        parts = path.split("/")
        if (
            len(parts) >= 2
            and parts[0] in {"test", "tests", "testing"}
            and all(s.replace("-", "_").isidentifier() for s in parts[1:])
            and any(k.startswith(path + "/") for k in files)
        ):
            found.add(path)
    return sorted(found)


# The V12 loader unpacks regular files into the disposable guest's /work.
_WORKER = r"""
import sys, os, json, threading, collections, contextlib, resource, tempfile
import importlib
importlib.invalidate_caches()
os.environ["PYTHONPATH"]="/work:/work/src:/work/_property:/deps"
sys.path.insert(0,"/work/src")
sys.path.insert(1,"/work/_property")
import pytest
from pathlib import Path
production = set(json.loads(Path("_h8_files.json").read_bytes()))
tracing = sys.argv[1]=="trace"
trace_data={}
mapping={}
truncated=set()
active=None
total=0
local=0
owner=threading.get_ident()
def symbol(code):
    if code not in mapping:
        path=code.co_filename.removeprefix("/work/")
        local_symbol=path in production and not code.co_name.startswith("<")
        label=f"{path}:{code.co_firstlineno}:{code.co_qualname}"
        mapping[code]=label if local_symbol else None
    return mapping[code]

def watcher(frame,event,arg):
    global total,local
    current=active
    if current is None or event not in ("call","line"):
        return watcher
    name=symbol(frame.f_code)
    if not name:
        return None
    if owner!=threading.get_ident():
        current["background"][name].add(frame.f_lineno)
        return watcher
    total+=1
    local+=1
    if local>2_000_000 or total>50_000_000:
        truncated.add("events")
        return None
    if event=="line":
        current["lines"][name].add(frame.f_lineno)
    elif frame.f_back:
        other=symbol(frame.f_back.f_code)
        if other:
            current["edges"].add((other,name))
    return watcher

class Log:
    def __init__(self):
        self.tests=[]
        self.passed=set()
        self.failed={}
        self.locations={}
        self.skipped=set()
        self.collection=[]
    def pytest_collection_finish(self,session):
        self.tests=[i.nodeid for i in session.items]
    def pytest_collectreport(self,report):
        if report.failed:
            self.collection.append(str(report.longrepr)[-480:])
    @pytest.hookimpl(hookwrapper=True,tryfirst=True)
    def pytest_runtest_makereport(self,item,call):
        outcome=yield
        report=outcome.get_result()
        if report.failed and call.excinfo is not None:
            # A unittest assertion often raises in unittest/case.py.
            # Bind to the innermost frame from the actual collected test file.
            frames=[entry.lineno+1 for entry in call.excinfo.traceback
                    if str(entry.path)==str(item.path)]
            report.h8_line=frames[-1] if frames else 0
    def pytest_runtest_logreport(self,report):
        if report.failed:
            self.locations[report.nodeid]=getattr(report,"h8_line",0)
            crash=getattr(report.longrepr,"reprcrash",None)
            detail=getattr(crash,"message",None) or str(report.longrepr)
            self.failed[report.nodeid]=[report.when,detail.splitlines()[0][:240].encode("utf8","backslashreplace").decode()]
        elif report.skipped:
            self.skipped.add(report.nodeid)
        elif report.when=="call" and report.passed:
            self.passed.add(report.nodeid)
    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_protocol(self,item,nextitem):
        global local
        local=0
        yield
    def phase(self,item,phase):
        global active
        if not tracing:
            yield
            return
        record={"lines":collections.defaultdict(set),"edges":set(),"background":collections.defaultdict(set)}
        active=record
        threading.settrace(watcher)
        sys.settrace(watcher)
        try:
            yield
        finally:
            sys.settrace(None)
            threading.settrace(None)
            active=None
            if record["background"]:
                guarded=trace_data.setdefault(item.nodeid,{}).setdefault("background",dict(lines={},edges=[]))
                for symbol_name,nums in record["background"].items():
                    guarded["lines"][symbol_name]=sorted(nums.union(guarded["lines"].get(symbol_name,[])))
            if record["lines"]:
                lines={k:sorted(v) for k,v in record["lines"].items()}
                trace_data.setdefault(item.nodeid,{})[phase]=dict(
                    lines=lines,edges=sorted(record["edges"]))
    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_setup(self,item):
        yield from self.phase(item,"setup")
    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_call(self,item):
        yield from self.phase(item,"call")
    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_teardown(self,item):
        yield from self.phase(item,"teardown")

log=Log()
# Repeated deprecations in busy loops otherwise accumulate unbounded pytest
# records. Preserve the first occurrence per location and explicit filters.
args=["-q","-W","default::DeprecationWarning","-c","/dev/null","--rootdir=/work","--tb=short","--disable-warnings","--ignore=_property","-p","no:cacheprovider","."]

args.extend("--ignore="+path for path in sys.argv[2:])

with (
    open(os.devnull,"w") as null,
    tempfile.TemporaryFile("w+",encoding="utf8",errors="backslashreplace") as err,
    contextlib.redirect_stdout(null),contextlib.redirect_stderr(err)
):
    code=pytest.main(args,plugins=[log])
    if code not in (0,1) and not log.collection:
        err.flush()
        err.seek(0)
        log.collection.append(err.read(4096)[-480:] or f"pytest exit {int(code)}")
examples=[]
if not code:
    import doctest, io
    for e in json.loads(Path("_h8_examples.json").read_bytes()):
        try:
            module=importlib.import_module(e["module"])
            namespace=dict(vars(module))
            namespace.update(vars(importlib.import_module(e["module"].split(".")[0])))
            example=doctest.DocTestParser().get_doctest(e["doc"],namespace,e["name"],"<doc>",0)
            runner=doctest.DocTestRunner()
            outcome=runner.run(example,out=io.StringIO().write)
            examples.append(bool(outcome.attempted and not outcome.failed))
        except Exception:
            examples.append(False)
result=dict(examples=examples,code=int(code),tests=sorted(log.tests),passed=sorted(log.passed),failed=sorted(log.failed),
            skipped=sorted(log.skipped),errors=log.failed,collection=log.collection,traces=trace_data,
            events=total,truncated=sorted(truncated),
            locations=log.locations,rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
print("H8RESULT"+json.dumps(result,sort_keys=True))
"""


def execute(files, production, *, trace=False, examples=()):
    require(
        "_h8_examples.json" not in files
        and "_h8_files.json" not in files
        and set(production) <= files.keys(),
        "invalid production paths",
    )
    start = time.monotonic_ns()
    # Dependency discovery always sees the pristine project and unchanged suite.
    baseline = (files | production) if isinstance(production, dict) else files
    deps = {
        k.replace("deps/", "_property/", 1): v
        for k, v in sources.deps(property_tests=True).items()
        if k.startswith(("deps/hypothesis", "deps/_hypothesis", "deps/sortedcontainers"))
    }
    if any(b"typing_extensions" in b for n, b in baseline.items() if n.endswith(".py")):
        pin = lg3_h_runtime.PINS["typing-extensions"]["sha256"]
        raw = (
            Path("results/full-application-rl/v13/local-generation-v3/h-v6/work/continuation")
            / (pin + ".whl")
        ).read_bytes()
        require(digest(raw) == pin, "changed typing-extensions")
        with zipfile.ZipFile(io.BytesIO(raw)) as wheel:
            deps["_property/typing_extensions.py"] = wheel.read("typing_extensions.py")
    deps.update(support(baseline))
    ignored = declared_exclusions(baseline)
    require(not files.keys() & deps.keys(), "dependency collision")
    result = sandbox.run(
        {
            **deps,
            **files,
            "_h8_examples.json": json.dumps(examples),
            "_h8_files.json": json.dumps(sorted(production)),
        },
        _WORKER,
        ["trace" if trace else "clean", *ignored],
        timeout=300 if trace else 120,
    )
    require(result.count("H8RESULT") == 1 and len(result) < 256 << 20, "invalid guest record")
    row = json.loads(result.partition("H8RESULT")[2])
    return dict(
        row,
        nonce=uuid.uuid4().hex,
        elapsed_ns=time.monotonic_ns() - start,
        suite_exclusions=ignored,
    )
