"""Controlled native tracing and primitive-value transfer inside one fresh offline build.

Only the two reviewed registrations can reach the builder. Compilation on the host
is for disassembly only. The tested code and observed operands stay in Docker.
"""

import ast
import dis
import inspect
import re
import secrets
import time
import types

from ..local_generation import runtime as legacy
from ..local_generation import sources as s
from ..local_generation.oracle import frame
from ..local_generation.sources import encode, require, sha
from . import intake

ROOT = s.ROOT.parent / "local-generation-v2"
CONV = "src/webcolors/_conversion.py"
NORM = "src/webcolors/_normalization.py"
TEST = "tests/test_conversion.py"
SELECTOR = TEST + "::test_hex_to_rgb"
END, PROD, GEN = "hex_to_rgb", "normalize_hex", "normalize_hex.<locals>.<genexpr>"
NAMES = ["white-three-digit", "white-six-digit", "navy"]
CASES = ["#fff", "#000080"]
NATIVE = ("native", "native-traced")
HOOKS = ("identity", "relevant", "irrelevant", "crossover")
CALL = b"normalize_hex(hex_value)"
SLICED = CALL + b"[1:]"
REGISTERED = "30ad799bf1946204210e36b57cecbc5e054a35e30e915d28883917fae95d27de"


def key(domain, value):
    return sha(encode(["lg2", domain, value]))


def profile(registered, observed, proof):
    """Select the minimum obligations. Physical evidence is checked separately."""
    direct = {"site", "return", "transfer"}
    extended = direct | {"operation", "interaction"}
    required = {
        "H": {"history"},
        "B": {"site"},
        "strict": direct | {"comparison"},
        "extended": extended,
        "flow": extended | {"constructor", "integer_read"},
    }
    return registered in required and observed == registered and set(proof) >= required[registered]


def edits(x):
    require(x.id == REGISTERED and x.record["included"] == {n: sha(b) for n, b in x.files.items()})
    out = []
    for path, text, pos, value in [
        (CONV, SLICED, len(CALL) + 1, b"2"),
        (NORM, b"2 * s for s in hex_digits", 0, b"1"),
    ]:
        b = x.files[path]
        require(b.count(text) == 1)
        start = b.index(text) + pos
        out.append([path, start, start + 1, b[start : start + 1].hex(), value.hex()])
    return out


def variant(x, mask):
    require(type(mask) is int and mask in range(4))
    files = x.files.copy()
    for bit, (path, start, end, old, new) in enumerate(edits(x)):
        if not mask & (1 << bit):
            original = files[path]
            require(original[start:end] == bytes.fromhex(old))
            files[path] = original[:start] + bytes.fromhex(new) + original[end:]
    return files


def _source(files, hook):
    data = files[CONV]
    require(data.count(CALL) == 2)
    tag = b"int(" + CALL + b"["
    require(data.count(tag) == 1)
    if hook:
        data = data.replace(tag, b"int(_lg_use(" + CALL + b")[")
    return data


def use_span(files, hook):
    node = next(
        f
        for f in ast.parse(_source(files, hook)).body
        if isinstance(f, ast.FunctionDef) and f.name == END
    )
    (call,) = [
        c
        for c in ast.walk(node)
        if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id == PROD
    ]
    return [call.lineno, call.end_lineno, call.col_offset, call.end_col_offset]


def _instructions(co):
    return [
        [
            i.offset,
            i.opname,
            list(i.positions),
            i.argval if i.opname in ("STORE_FAST", "LOAD_FAST") else None,
        ]
        for i in dis.get_instructions(co)
    ]


def maps(files, hook):
    out = {}
    for path, b in [(CONV, _source(files, hook)), (NORM, files[NORM])]:
        pending = [compile(b, path, "exec", dont_inherit=True)]
        while pending:
            co = pending.pop()
            pending.extend(c for c in co.co_consts if isinstance(c, types.CodeType))
            if co.co_qualname in (END, PROD, GEN):
                require(co.co_qualname not in out)
                out[co.co_qualname] = [path, sha(b), co.co_firstlineno, _instructions(co)]
    require(set(out) == {END, PROD, GEN})
    return out


def normalized(mask, value):
    body = value[1:].lower()
    if len(body) == 3 and mask & 2:
        body = "".join(ch * 2 for ch in body)
    return "#" + body


def interpret(mask, operand):
    value = int(operand[1 if mask & 1 else 2 :], 16)
    return value, (value >> 16, (value >> 8) & 255, value & 255)


def rgb(mask, value):
    return interpret(mask, normalized(mask, value))[1]


def request(x, files, study, domain, mask, repeat, producer, donors=None, nonce=None):
    require(study in ("open", "flow") and type(mask) is int and -1 <= mask <= 3)
    require(type(repeat) is int and repeat in (0, 1) and s.HEX.fullmatch(producer))
    require(type(domain) is str and domain in (*NATIVE, "raw", *HOOKS))
    require(mask != -1 or domain in NATIVE)
    require((donors is not None) == (domain == "crossover"))
    if donors is not None:
        require(donors == [frame(normalized(mask ^ 2, c)) for c in CASES])
    if study == "open":
        require(domain == "native" and mask == -1 and files == x.files)
    else:
        require(files == variant(x, 3 if mask == -1 else mask))
    p = x.record["plan"]
    hashes = {n: sha(b) for n, b in files.items()}
    require(set(hashes) == set(x.record["included"]))
    physical = secrets.token_hex(16) if nonce is None else nonce
    require(type(physical) is str and re.fullmatch("[0-9a-f]{32}", physical))
    return dict(
        study=study,
        domain=domain,
        source=x.id,
        files=hashes,
        tree=key("tree", [[n, "100644", hashes[n]] for n in sorted(hashes)]),
        variant=sha(encode(hashes)),
        mask=mask,
        repeat=repeat,
        nonce=physical,
        producer=producer,
        marker=mask == -1 and domain == "native" and repeat == 0,
        suite=p["suite"],
        selectors=[SELECTOR] if study == "flow" else p["suite"],
        production=sorted(n for n in files if s.production(n, p["roots"])),
        donors=donors,
        base=legacy.sandbox.BASE,
        wheels=legacy.WHEELS,
        edge=edits(x) if study == "flow" else None,
        inputs=[frame(v) for v in CASES] if domain not in NATIVE else [],
        trace=domain != "native",
    )


def envelope(q, d):
    require(type(d) is dict and d["nonce"] == q["nonce"] and d["uid"] == 65534)
    require(d["before"] == d["after"] == q["variant"] == sha(encode(q["files"])))
    require(d["teardown"] is True and d["fresh"] is True)
    require(d["shared"] is False and d["proxy"] is False)
    require(all(type(d[k]) is int for k in ("ns", "cpu", "peak", "size", "code", "status")))
    require(0 < d["ns"] <= 90_000_000_000 and 0 <= d["cpu"] <= 60_000_000_000)
    require(0 < d["peak"] <= 512 << 20 and 0 <= d["size"] < 8 << 20)
    require(d["code"] == d["status"] and d["code"] in (0, 1) and d["error"] == [])


# These source fragments are only included in the fixed, offline guest process.
_GUEST = r"""
import dis,sys,os,hashlib,json
from pathlib import Path
class Trace:
    def __init__(self, config):
        self.maps={}
        self.cases=[]
        self.sites={}
        self.pending={}
        self.frames={}
        self.active=None

    def start(self,node):
        self.frames.clear()
        self.pending.clear()
        self.active=dict(node=node,frames=[],events=[],input=None,raw=None,result=None,hook=None)
        self.cases.append(self.active)
        # CPython 3.12 enables opcode events when settrace sees an opted-in frame.
        sys._getframe().f_trace_opcodes=True
        sys.settrace(self.observe)

    def stop(self):
        sys.settrace(None)
        assert not self.pending
        self.active=None
        self.frames.clear()

    def pytest_runtest_call(self,item):
        self.start(item.nodeid)

    def pytest_runtest_logreport(self,report):
        if report.when=="call":
            self.stop()

    def finish(self):
        return dict(maps=self.maps,cases=self.cases)

    def local(self,f,name):
        v=f.f_locals.get(name)
        return frame(v) if type(v) in (int,str,bool,type(None)) else None

    def observe(self,f,event,arg):
        c=f.f_code
        name=c.co_qualname
        if name not in (END,PROD,GEN):
            return None
        path=CONV if name==END else NORM
        assert Path(c.co_filename).resolve()==Path.cwd()/path
        case=self.active
        if event=="call":
            if f not in self.frames:
                if name not in self.maps:
                    raw=Path(path).read_bytes()
                    if path==CONV and config["domain"] in HOOKS:
                        raw=hook_source(raw)
                    inst=_instructions(c)
                    self.maps[name]=[path,hashlib.sha256(raw).hexdigest(),c.co_firstlineno,inst]
                    self.sites[name]={i[0]:i for i in inst}
                parent=self.frames.get(f.f_back)
                num=len(self.frames)+1
                assert num<=20000
                self.frames[f]=num
                case["frames"].append([num,parent,name,f.f_back.f_lasti if parent else None])
                if name==END:
                    case["input"]=frame(f.f_locals["hex_value"])
                if name==PROD:
                    case["argument"]=frame(f.f_locals["hex_value"])
            f.f_trace_opcodes=True
            f.f_trace_lines=False
            return self.observe
        if f in self.pending:
            entry,key=self.pending.pop(f)
            entry[2]=self.local(f,key)
        if event=="opcode":
            _,op,_,local=self.sites[name][f.f_lasti]
            v=self.local(f,local) if op=="LOAD_FAST" else None
            entry=[self.frames[f],f.f_lasti,v]
            case["events"].append(entry)
            assert len(case["events"])<=100000
            if op=="STORE_FAST":
                self.pending[f]=(entry,local)
        elif event=="exception":
            raise AssertionError("exception in registered path")
        elif event=="return":
            op=dis.opname[c.co_code[f.f_lasti]]
            assert op in ("RETURN_VALUE","RETURN_CONST","YIELD_VALUE")
            if name==PROD:
                case["raw"]=frame(arg)
            if name==END:
                from webcolors._types import IntegerRGB
                assert type(arg) is IntegerRGB and IntegerRGB._fields==("red","green","blue")
                assert len(arg)==3 and all(type(v) is int for v in arg)
                case["result"]=[IntegerRGB.__module__,IntegerRGB.__qualname__,list(IntegerRGB._fields),
                                frame(tuple(tuple.__getitem__(arg,i) for i in range(3)))]
            if name==GEN and op=="YIELD_VALUE":
                case["events"][-1][2]=frame(arg)
        return self.observe

def hook_source(b):
    old=b"int(normalize_hex(hex_value)["
    assert b.count(old)==1
    return b.replace(old,b"int(_lg_use(normalize_hex(hex_value))[")
"""
_PROBE = r"""
import webcolors._conversion as module
import webcolors._normalization as normalized
assert Path(module.__file__).resolve()==Path.cwd()/CONV
assert Path(normalized.__file__).resolve()==Path.cwd()/NORM
assert module.normalize_hex is normalized.normalize_hex
t=Trace(config)
def _lg_use(value):
    assert type(value) is str and t.active["hook"] is None
    mode=config["domain"]
    if mode=="identity":
        used=value
    elif mode=="irrelevant":
        used="!"+value[1:]
    elif mode=="relevant":
        used=value[:-1]+("1" if value[-1]=="0" else "0")
    else:
        assert mode=="crossover"
        tag,used=config["donors"][len(t.cases)-1]
        assert tag=="str" and type(used) is str
    t.active["hook"]=[frame(value),frame(used)]
    return used
if config["domain"] in HOOKS:
    # Compile only the reviewed span change in a fresh module namespace.
    scope=dict(module.__dict__)
    scope["_lg_use"]=_lg_use
    exec(compile(hook_source(Path(CONV).read_bytes()),str(Path.cwd()/CONV),"exec",
                 dont_inherit=True),scope)
    fn=scope[END]
    assert scope[PROD] is normalized.normalize_hex
else:
    fn=module.hex_to_rgb
for tag,value in config["inputs"]:
    assert tag=="str"
    t.start(None)
    try:
        fn(value)
    finally:
        t.stop()
data=dict(nonce=config["nonce"],nodes=[],rows=[],code=0,error=[],
          imports=sorted([NORM,CONV]),trace=t.finish())
with open("/tmp/receipt","xb") as out:
    out.write(json.dumps(data,sort_keys=True,separators=(",",":")).encode())
"""


def _launch(files, q):
    config = dict(q, files=sorted(files))
    prelude = "config=" + repr(config) + "\n"
    trace = ""
    if q["trace"]:
        trace = "END,PROD,GEN,CONV,NORM,HOOKS=" + repr((END, PROD, GEN, CONV, NORM, HOOKS)) + "\n"
        trace += inspect.getsource(frame) + "\n" + inspect.getsource(_instructions) + "\n" + _GUEST
    child = prelude + trace + "\n" + legacy.ENCODER
    child += (
        legacy.CHILD.replace('*config["suite"]', '*config["selectors"]')
        if q["domain"] in NATIVE
        else _PROBE
    )
    require(len(child.encode()) < 120000)
    parent = legacy.PARENT.replace(
        "p.is_symlink()", "stat.S_IMODE(p.stat().st_mode)!=0o644 or p.is_symlink()"
    )
    require(parent != legacy.PARENT)
    script = prelude + "child=" + repr(child) + "\n" + legacy.FALLBACK + parent
    require(sum(map(len, files.values())) + len(script.encode()) <= 32 << 20)
    return s.decode(legacy.sandbox.batch(files, script, timeout=150).rstrip().encode())


def execute(x, files, q):
    # Re-read the trusted projection. No arbitrary packages, expressions or patches.
    require(x.record["plan"] in s.OPEN)
    trusted = intake.load(dict(x.record["plan"], approval=x.id))
    require(intake.workspace(trusted, files) == q["tree"])
    require(x.id == trusted.id and x.files == trusted.files)
    req = request(
        trusted,
        files,
        q["study"],
        q["domain"],
        q["mask"],
        q["repeat"],
        q["producer"],
        q["donors"],
        q["nonce"],
    )
    require(encode(req) == encode(q))
    ROOT.mkdir(exist_ok=True, parents=True)
    require(not (s.ROOT / "builder-inflight.json").exists(), "older builder cordoned")
    t0 = time.perf_counter_ns()
    data = legacy.guarded_build(ROOT, q["nonce"], lambda: _launch(files, req))
    return dict(
        request=req, request_id=key("native", req), data=data, wall=time.perf_counter_ns() - t0
    )


def _transfer(q, mask, value):
    raw = normalized(mask, value)
    mode = q["domain"]
    if mode == "irrelevant":
        used = "!" + raw[1:]
    elif mode == "relevant":
        used = raw[:-1] + ("1" if raw[-1] == "0" else "0")
    elif mode == "crossover":
        used = q["donors"][CASES.index(value)][1]
    else:
        used = raw
    return raw, used


def _invocation(files, hook):
    # f_lasti in a parent calling Python points inside the CALL cache on 3.12.
    # Find it by decoding the actual, independently compiled instruction stream.
    body = compile(_source(files, hook), CONV, "exec", dont_inherit=True)
    (fn,) = [c for c in body.co_consts if isinstance(c, types.CodeType) and c.co_name == END]
    span = use_span(files, hook)
    ops = list(dis.get_instructions(fn, show_caches=True))
    (pos,) = [i for i, op in enumerate(ops) if op.opname == "CALL" and list(op.positions) == span]
    while ops[pos + 1].opname == "CACHE":
        pos += 1
    return ops[pos].offset


def _expected(xmap, files, q, node, value):
    """Independent branch interpreter for the pinned, finite webcolors diagnostic."""
    mask = q["mask"] if q["mask"] >= 0 else 3
    raw, used = _transfer(q, mask, value)
    hook = q["domain"] in HOOKS
    integer, out = interpret(mask, used)
    frames = [[1, None, END, None], [2, 1, PROD, _invocation(files, hook)]]
    events = []
    span = use_span(files, hook)
    short = len(value) == 4
    if short:
        frames.append([3, 2, GEN, 178])
    for off, op, loc, local in xmap[END][3]:
        if op == "RESUME":
            continue
        operand = {"hex_value": frame(value), "int_value": frame(integer)}.get(local)
        events.append([1, off, operand])
        if op != "CALL" or loc != span:
            continue
        for p, code, where, name in xmap[PROD][3]:
            if code == "RESUME" or where[0] == 50 or (where[0] == 53 and not short):
                continue
            digits = raw[1:] if p >= 186 else value[1:]
            events.append(
                [2, p, {"hex_value": frame(value), "hex_digits": frame(digits)}.get(name)]
            )
            if p == 178:
                events.append([3, 6, None])
                for char in value[1:]:
                    yielded = char * (2 if mask & 2 else 1)
                    for i in (8, 12, 14, 16, 18, 22, 26, 28):
                        events.append(
                            [3, i, {12: frame(char), 16: frame(char), 22: frame(yielded)}.get(i)]
                        )
                events.extend([[3, 8, None], [3, 32, None]])
    return dict(
        input=frame(value),
        node=node,
        frames=frames,
        argument=frame(value),
        events=events,
        raw=frame(raw),
        hook=[frame(raw), frame(used)] if hook else None,
        result=["webcolors._types", "IntegerRGB", ["red", "green", "blue"], frame(out)],
    )


def _phases(q, d):
    require(
        d["imports"]
        and d["imports"] == sorted(set(d["imports"]))
        and set(d["imports"]) <= set(q["production"])
    )
    if q["domain"] not in NATIVE:
        require(
            d["nodes"] == d["rows"] == []
            and d["code"] == 0
            and d["imports"] == sorted([CONV, NORM])
        )
        return [(None, v) for v in CASES]
    nodes = d["nodes"]
    require(nodes and len(nodes) == len(set(nodes)))
    flow = q["study"] == "flow"
    if flow:
        require(nodes == [f"{SELECTOR}[{n}]" for n in NAMES] and {CONV, NORM} <= set(d["imports"]))
    else:
        require({n.split("::", 1)[0] for n in nodes} == set(q["selectors"]))
    mask = q["mask"] if q["mask"] >= 0 else 3
    count = 0
    rows = iter(d["rows"])
    for i, node in enumerate(nodes):
        skipped = False
        for phase in ("setup", "call", "teardown"):
            if skipped and phase == "call":
                continue
            row = next(rows, None)
            require(
                type(row) is list and len(row) == 5 and row[:2] == [node, phase] and row[4] is False
            )
            failed = (
                flow and phase == "call" and ((i == 0 and mask != 3) or (i == 1 and not (mask & 1)))
            )
            if failed:
                err = row[3]
                require(row[2] == "failed" and type(err) is list and len(err) == 4)
                red = rgb(mask, "#fff" if i == 0 else "#ffffff")[0]
                require(
                    type(err[3]) is str
                    and err[3].splitlines()[2:]
                    == [f"  At index 0 diff: 255 != {red}", "  Use -v to get more diff"],
                    "failure incompatible with observed field",
                )
                require(
                    err[:3] == ["assertion", TEST, 83]
                    and err[3].startswith("assert (255, 255, 255) == IntegerRGB(")
                )
                count += 1
            elif not flow and phase != "teardown" and row[2] == "skipped":
                require(row[3] is None)
                skipped = True
            else:
                require(row[2:4] == ["passed", None])
    require(not list(rows) and d["code"] == int(count > 0))
    return list(zip(nodes, ["#fff", "#ffffff", "#000080"], strict=True)) if flow else []


def verify(x, files, q, result):
    require(type(result) is dict and set(result) == {"request", "request_id", "data", "wall"})
    expected = request(
        x,
        files,
        q["study"],
        q["domain"],
        q["mask"],
        q["repeat"],
        q["producer"],
        q["donors"],
        q["nonce"],
    )
    require(encode(result["request"]) == encode(q) == encode(expected))
    require(result["request_id"] == key("native", q))
    require(type(result["wall"]) is int and 0 < result["wall"] <= 155_000_000_000)
    d = result["data"]
    require(
        set(d)
        == set(
            "nonce nodes rows imports code error trace before after uid shared proxy "
            "fresh status size teardown ns cpu peak".split()
        )
    )
    envelope(q, d)
    require(d["ns"] <= result["wall"], "child duration exceeds run")
    inputs = _phases(q, d)
    if q["trace"]:
        positions = maps(files, q["domain"] in HOOKS)
        cases = [_expected(positions, files, q, n, v) for n, v in inputs]
        require(
            encode(d["trace"]) == encode(dict(maps=positions, cases=cases)),
            "observed flow mismatch",
        )
        anchors(x, d["trace"], q["domain"])
    else:
        require(d["trace"] is None)
    return True


def anchors(x, trace, mode):
    """Translate an original literal's byte span and prove its observed multiplicity."""
    case = trace["cases"][0]
    require(case["input"] == frame(CASES[0]))
    out = []
    for path, start, end, *_ in edits(x):
        prefix = x.files[path][:start]
        line = prefix.count(b"\n") + 1
        col = len(prefix.rsplit(b"\n", 1)[-1])
        if path == CONV and mode in HOOKS:
            col += len(b"_lg_use()")
        name, ordinal, hits = (END, 1, 1) if path == CONV else (GEN, 3, 3)
        require(case["frames"][ordinal - 1][0:3] == [ordinal, None if ordinal == 1 else 2, name])
        co = trace["maps"][name]
        matches = [
            op[0]
            for op in co[3]
            if op[1] == "LOAD_CONST" and op[2] == [line, line, col, col + end - start]
        ]
        require(co[0] == path and len(matches) == 1)
        offset = matches[0]
        require(case["events"].count([ordinal, offset, None]) == hits, "unobserved literal")
        out.append([path, start, end, ordinal, offset, hits])
    return out
