"""Single-build protocol for pinned reviews only. No learner or agent execution."""

import inspect
import json
import secrets
import time
from pathlib import Path

from ...v12 import sandbox
from ...v12.sources import WHEELS
from .sources import OPEN, decode, encode, key, require, sha

CHILD = r"""
import os,sys,json,pytest,hashlib,resource
from pathlib import Path
import time
P=Path.cwd()
class Recorder:
    def __init__(self):
        self.nodes=[]
        self.rows=[]
        self.errors=[]
    def pytest_collection_finish(self,session):
        self.nodes=[item.nodeid for item in session.items]
    def pytest_collectreport(self,report):
        if report.failed or report.skipped:
            self.errors.append(str(report.longrepr)[-450:])
    @pytest.hookimpl(hookwrapper=True,tryfirst=True)
    def pytest_runtest_makereport(self,item,call):
        outcome=yield
        report=outcome.get_result()
        exc=call.excinfo
        report.lg_native_assertion=bool(exc is not None and exc.type is AssertionError)
    def pytest_runtest_logreport(self,report):
        why=None
        if report.failed:
            x=getattr(report.longrepr,"reprcrash",None)
            if x:
                msg=x.message.lstrip()
                kind="assertion" if getattr(report,"lg_native_assertion",False) is True else "other"
                loc=Path(x.path).resolve()
                position=loc.relative_to(P).as_posix() if loc.is_relative_to(P) else ""
                why=[kind,position,x.lineno,msg[:180]]
            else:why=["other","",0,"no crash frame"]
        self.rows.append([report.nodeid,report.when,report.outcome,why,hasattr(report,"wasxfail")])
rec=Recorder()
plugins=[rec]
tracer=Trace(config) if config["trace"] else None
if tracer:plugins.append(tracer)
code=int(pytest.main(["-q","-p","no:cacheprovider","--tb=short","--disable-warnings",
                     "--capture=no",*config["suite"]],plugins=plugins))
loaded=set()
for m in list(sys.modules.values()):
    if m is None:continue
    path=vars(m).get("__file__") if type(m) is type(sys) else None
    if type(path) is str and path.startswith(str(P)+"/"):
        rel=Path(path).relative_to(P).as_posix()
        if rel in config["production"]:loaded.add(rel)
data=dict(nonce=config["nonce"],nodes=rec.nodes,rows=rec.rows,code=code,
          imports=sorted(loaded),error=rec.errors,trace=tracer.finish() if tracer else None)
with open("/tmp/receipt","xb") as out:
    out.write(bounded(data))
sys.exit(code)
"""

PARENT = r"""
import subprocess,resource,hashlib,json,os,sys,signal,stat,time,tempfile
from pathlib import Path
def digest():
    values={}
    for name in config["files"]:
        p=Path(name)
        if p.is_symlink() or not p.is_file() or p.stat().st_nlink!=1 or p.stat().st_size>16<<20:
            raise ValueError("workspace type")
        values[name]=hashlib.sha256(p.read_bytes()).hexdigest()
    raw=json.dumps(values,sort_keys=True,separators=(",",":")).encode()
    return hashlib.sha256(raw).hexdigest()
def setup():
    for k,v in (("AS",512<<20),("CPU",60),("NPROC",48),("FSIZE",8<<20),("CORE",0)):
        resource.setrlimit(getattr(resource,"RLIMIT_"+k),(v,v))
before=digest()
mark=Path(".lg1-marker")
fresh=not mark.exists()
if config["marker"]:mark.write_text("reset-control")
os.environ["PYTHONHASHSEED"]="0"
start=time.monotonic_ns()
with tempfile.TemporaryFile() as output:
    proc=subprocess.Popen([sys.executable,"-B","-c",child],start_new_session=True,
                          preexec_fn=setup,stdout=output,stderr=subprocess.STDOUT)
    clean=True
    try:status=proc.wait(timeout=90)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid,signal.SIGKILL)
        proc.wait(timeout=4)
        status=-1
        clean=False
    try:
        os.killpg(proc.pid,signal.SIGKILL)
        clean=False
    except ProcessLookupError:pass
    size=output.seek(0,2)
    output.seek(max(size-480,0))
    tail=output.read().decode(errors="replace")
end=time.monotonic_ns()
r=resource.getrusage(resource.RUSAGE_CHILDREN)
path=Path("/tmp/receipt")
if not path.is_file() or path.lstat().st_size==0:
    data=empty_receipt(config["nonce"],status,tail)
else:
    meta=path.lstat()
    if not stat.S_ISREG(meta.st_mode) or meta.st_nlink!=1 or meta.st_size>8<<20:
        raise ValueError("receipt cap")
    payload=path.read_bytes()
    data=json.loads(payload)
    if json.dumps(data,sort_keys=True,separators=(",",":")).encode()!=payload:
        raise ValueError("receipt format")
data.update(before=before,after=digest(),uid=os.getuid(),shared=False,
            proxy=any(os.getenv(s) for s in (
                "HTTP_PROXY","HTTPS_PROXY","ALL_PROXY","http_proxy","https_proxy")),
            fresh=fresh,status=status,size=size,teardown=clean,ns=end-start,
            cpu=int(1e9*(r.ru_utime+r.ru_stime)),peak=r.ru_maxrss*1024)
print(json.dumps(data,sort_keys=True,separators=(",",":")))
"""


def _launch(files, req):
    prefix = ""
    if req["trace"]:
        prefix = Path(__file__).with_name("oracle.py").read_text().split("# Controller boundary")[0]
        prefix += Path(__file__).with_name("tracing.py").read_text().split("# Host analysis")[0]
    config = {k: v for k, v in req.items() if k != "files"}
    config["files"] = list(files)
    prelude = "config=" + repr(config) + "\n"
    child = prelude + prefix + "\n" + ENCODER + (PROBE if req.get("probe") else CHILD)
    require(len(child.encode()) < 120000)
    script = prelude + "child=" + repr(child) + "\n" + FALLBACK + PARENT
    require(sum(map(len, files.values())) + len(script.encode()) <= 32 << 20)
    return decode(sandbox.batch(files, script, timeout=150).rstrip().encode())


def request(src, repeat=0, trace=False, marker=False, edits=(), history=False):
    from .sources import REGRESSION, historical, production, reviewed

    require(reviewed(src), "source not admitted")
    p = src.record["plan"]
    require(
        p in OPEN + REGRESSION
        and src.record["included"] == {k: sha(v) for k, v in src.files.items()}
    )
    require(not (history and edits))
    files = historical(src).files if history else src.files.copy()
    if edits:
        from .generators import apply

        files = apply(src, edits)
    prod = sorted(k for k in files if production(k, p["roots"]))
    digests = {k: sha(v) for k, v in files.items()}
    req = dict(
        source=src.id,
        nonce=secrets.token_hex(16),
        repeat=repeat,
        trace=trace,
        marker=marker,
        files=digests,
        suite=p["suite"],
        production=prod,
        variant=sha(encode(digests)),
        base=sandbox.BASE,
        wheels=WHEELS,
    )
    return _issue(files, req)


def guarded_build(root, nonce, launch):
    """An interrupted launch cordons this study's local builder across processes."""
    from . import audit as a
    from .sources import regular

    path = regular(regular(root) / "builder-inflight.json")
    try:
        a.write(path, dict(nonce=nonce))
    except FileExistsError as exc:
        raise a.Incomplete("builder busy or teardown review pending") from exc
    value = launch()
    if value.get("nonce") != nonce or value.get("teardown") is not True:
        raise a.Incomplete("builder teardown has not been proven")
    require(a.read(path) == dict(nonce=nonce))
    path.unlink()
    return value


def run(files, req):
    _claim(files, req)
    start = time.perf_counter_ns()
    from .sources import ROOT

    data = guarded_build(ROOT, req["nonce"], lambda: _launch(files, req))
    result = dict(
        request=req, request_id=key("native", req), data=data, wall=time.perf_counter_ns() - start
    )
    if req.get("probe"):
        validate_probe(result)
    elif data.get("code") in (0, 1) and not data.get("error"):
        validate(result)
    return result


def execute(src, **opts):
    return run(*request(src, **opts))


def _protocol(result, probe=False):
    import re

    from .sources import HEX

    require(type(result) is dict and set(result) == {"request", "request_id", "data", "wall"})
    req, d = result["request"], result["data"]
    require(type(req) is dict and type(d) is dict)
    expected = set(
        "source nonce repeat trace marker files suite production variant base wheels".split()
    )
    if probe:
        expected.add("probe")
    require(set(req) == expected)
    require(req["base"] == sandbox.BASE and req["wheels"] == WHEELS)
    require(all(type(req[k]) is bool for k in ("trace", "marker")))
    require(type(req["repeat"]) is int and req["repeat"] in (0, 1))
    require(re.fullmatch("[a-f0-9]{32}", req["nonce"]) and HEX.fullmatch(req["source"]))
    require(all(HEX.fullmatch(h) for h in req["files"].values()))
    require(req["production"] == sorted(set(req["production"])))
    require(set(req["production"]) <= req["files"].keys())
    require(
        set(req["suite"]) <= req["files"].keys()
        and not set(req["suite"]).intersection(req["production"])
    )
    require(all(type(d[k]) is int for k in ("uid", "status", "size", "ns", "cpu", "peak")))
    require(all(type(d[k]) is bool for k in ("shared", "proxy", "fresh", "teardown")))
    require(type(result["wall"]) is int and 0 < d["ns"] <= min(result["wall"], 90_000_000_000))
    require(0 <= d["cpu"] <= 60_000_000_000 and 0 < d["peak"] <= 512 << 20)
    if not probe:
        require(
            set(d)
            == set(
                "nonce nodes rows imports code error trace before after uid shared proxy "
                "fresh status size teardown ns cpu peak".split()
            )
        )
        require(type(d["code"]) is int and type(d["error"]) is list)
        require(all(type(x) is str for x in d["error"]))
        require(type(d["imports"]) is list and d["imports"] == sorted(set(d["imports"])))
        require(type(d["rows"]) is list and type(d["nodes"]) is list)
        require(all(type(row) is list and len(row) == 5 and row[4] is False for row in d["rows"]))


# Exposed discovery regressions only. These are not independent curator approvals.
# Pin the joint native node/import inventory, trace locations, and whether capture
# was truncated. Inputs: scale-06, history-replay-02 and trace-pilot-02.
_OPEN_PINS = {
    "d3a69cc9674ac60a2a335a43982d44fa9a2cf77fc20506f222c6933ad11869ea": (
        "9d6964376460ad96420756264d2a104e888b9632e2748b4883c94221f58b11a8",
        "e4869cc2cca52a9e1dba8f5a1c52e98a37365da4e2ca22b795482c1f6cb88080",
        False,
    ),
    "0fc4331c7c5393818c2635aafb9622e7ab43ed952b6fd817b65e3730aa411168": (
        "ad3a895fd72d9331cae466eb87099fc10813d84845f4fa260cdb199380a93c35",
        "b6b639d0518176ccacc28fa07abcc3b0dff9370c60f5a75d80664acc8c466b66",
        True,
    ),
    "7b2a59aaa4180c41a3e1c3e25696ae4541d7dcd7e158bae8eb3e5a75e33330d6": (
        "c8914ec157bb5748731a01d8871993184ded04d711420a38b8e63d2654ff7b0b",
        "62825bb06cad211053b8e90c7fa0ae6e55068afd3d8011ccfd9210244d7181d2",
        True,
    ),
    "7ba319a37374363047977bd31cf7360f3f71f3302005c83a0ee09cd359b63078": (
        "63272a0d18b24bf892b8e5e39f925be890a125d85d4c0da794014a9bafb90cf1",
        "d88ca12c430ed6a8c77b6362647791850ec4ecd9ee0c54e3129ffb48fc93786a",
        False,
    ),
    "4791a538d4caf90db448095ce3c7114e93ef45061835e2fd5afd477404ee1f44": (
        "94fddc84d42ee0c224f3bc21ad7fb4b51583a050108330e568a54719a7f07657",
        "35da9921bd053d6042ec80d4b69c22e094f81cd268583cd07cde3857a934e239",
        True,
    ),
    "0c70eeb69523ef89c09c45708c337b96fa957a2fe7dcf56306a69fe91caa4b64": (
        "3eab45db0400896136cb7b611e48507b55a3b1fbed443bd68925a96337265197",
        "b41c4122723263117f300de88666c2844205de4133dcfd41e27729579e82d857",
        False,
    ),
    "b6f565eae7081908f68d0679428f180676f2acd86a6f7c6bfa38ebfa79a7e153": (
        "329e4dc129ac7e73e585c3f4dd6625e0e9904a29eb838d2625be29d79e094cc3",
        "2e42cf37cb2581f136db324197aa86d83ab1c7f54937506d4596b258cd32b438",
        False,
    ),
    "d52deb0355e4b7e55205bdf56216dba2d49e56b9aaee12132688bc760faacd74": (
        "3ae437e93d85da4efc68858d371ade75bb63adb7495083853c60940c83682b18",
        "a18ae9010310be337b85f0fd62941c061ec8611d81591e88ca491073586752ee",
        False,
    ),
    "a65fdbf3fa52f48c613b3219e780622a12cdbd08e072b38a834dd3e9e1f14cce": (
        "282204af296f452c820718da62abaa63ab70adb1b7dba207c4d91b80cae4e05e",
        "714abc70ea301e8472078e9b67daddfdf8654f3b707c79d3bb6e4cb0145a44fb",
        False,
    ),
    "966126ab1ae696600953ae1224a76038640e1683dacdfa457f706ee34ca92530": (
        "a5f97d4217f4fe948d36637838b475a113be28855927c3782125b583ccd84077",
        "16c18338f04c61674173200622c3d9358ba8eee12528e1ebaf46f7389f81c5bd",
        True,
    ),
    "30ad799bf1946204210e36b57cecbc5e054a35e30e915d28883917fae95d27de": (
        "f190aa358914071e36b920433c6468289b24261f3471ddc9b44437c4c328d688",
        "6631740927da3d4529d111413f74dfb6af423ef9b7e6760d9fa13e3eb1b312c8",
        False,
    ),
    "6d0fd9a8f09b9b65b9d75a3239c51df41b2c7c558bcd3a6d4b33e17642aeb211": (
        "80f507639de2e601f82795de3311693f273c637ac72a7b32846d18b2a34e2ef2",
        None,
        None,
    ),
    "85f58f5ebf20242e44aefc493905c5422711a5e6dc5be05e22887d1cdbc2bfe2": (
        "eefd0226e9df8f69f5e4940584c1bf6cf09763f8a28a19641a49e06a34432bf0",
        None,
        None,
    ),
    "98bb6f5d75cace7788d2b6f0951ed113b4d9d36db34b8f6850822ee7ab8026d1": (
        "27d89cca807b43e85a55d47f20c94d8da3279e1ccd30b0148dbf9f75b731507f",
        None,
        None,
    ),
    "25f37a84f03cf0d44fa977012bf9ce485f1e843229eb6a5f01e2e866be6e9155": (
        "30c84de301619fc1cce68eab8b17958b2b9819056caa8172efcb24f3fa149a69",
        None,
        None,
    ),
    "11577a508ecc12c11d6bfa80c48ad8276773ad79415c47c7ae54bd45a79d317c": (
        "ceca88dc40af6192829f24d07c064d22a890f7289fe2b0c5458ff9d44ad9946f",
        None,
        None,
    ),
    "6b2bb8534a47ab50383b506dbc82c00fe70273b2e3e18953566a01b42a0b2f28": (
        "0a771ef1caa762410ae6bbbc60c4c13c279aaf4aae3f3a54a81306eb06f796f5",
        None,
        None,
    ),
    "1a0d7fa18ee39195487d3bcc93960ae7f19a9311b694f3f654a0d73164e5d958": (
        "f76319510035a9af6ad19cda0ab1d71e3a003efb6c74cd993c61616d443c3fc2",
        None,
        None,
    ),
    "000396dfa47c78b2117efa74e29f9a79f334ef80223269be192b4ad61c655d96": (
        "40da696c4428f9de3ee265a43f45cec1afc86d37595bc4b515c9905b219b5075",
        None,
        None,
    ),
    "a31eea8747568a68bb541eff17edda73c8cd108ac9a2d9535ceec11db9bb3697": (
        "7bfd00efabc6696108ccd24c18460630a7b7ddffcb57304f90e4b3f2cc4d5413",
        None,
        None,
    ),
    "b25add2349f302b82e9a6dd96b6977d80d9b40f1769d64c9ca19a2a3e1735547": (
        "f5d9e294f801e64a40440198e3b7fc8df19dc74279b9e0201015072471eff0b2",
        None,
        None,
    ),
    "b213d2a6689b427cb4018f15008fafdb186a0ff89c8881c5c1e2d993e5f5c364": (
        "4e5a30f20e8dc1ba699f30c56be1a3dbb49dc0f42f349df7e89c6eb26a0d622f",
        None,
        None,
    ),
    "e05a2df7742037130a32f166c3919344bf2af8a4d22bc9dcf254ac430de7e107": (
        "a0f0adf9a791242ad9c4ee53b1eeb244c3924e527aea2c3487b9a127555b1382",
        None,
        None,
    ),
}


# Setup and call skips, plus formal names per invocation on the open inventories.
_OPEN_DOMAINS = {
    "d3a69cc9674ac60a2a335a43982d44fa9a2cf77fc20506f222c6933ad11869ea": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        "d263eccc8df8c97425b1ed200213f3781c60790b98c420f018ed3da4a48fac93",
    ),
    "0fc4331c7c5393818c2635aafb9622e7ab43ed952b6fd817b65e3730aa411168": (
        "282d5a37e3a2c9a3805e4172f3ecfb24c26f87dbcd3a5b15c89aecdbb027412a",
        "deed3bac0672bc4f4b4315e8189cbeb57040dc10a99ce3f14520e38f07bc1498",
    ),
    "7b2a59aaa4180c41a3e1c3e25696ae4541d7dcd7e158bae8eb3e5a75e33330d6": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        "b54136f51fe2e43512bbf4cbda657c1788a1c5a2357a5079fc295c7e8957966c",
    ),
    "7ba319a37374363047977bd31cf7360f3f71f3302005c83a0ee09cd359b63078": (
        "f5dd6118104454506484195e556e8940183cd9b6e60134f9e991d14d14ed4871",
        "e4f35554c241d891bcb4b7e0eb00534e517b9d0de3b69ec315f9ef644aea99fc",
    ),
    "4791a538d4caf90db448095ce3c7114e93ef45061835e2fd5afd477404ee1f44": (
        "dc0d5e91a5b0814b081c90105fe16754c500b7d650038a76ea5699688fb2fc27",
        "3cd3b67602d75548faa8081b8db88954df3ce3ef919d91afbefc44135a74f932",
    ),
    "0c70eeb69523ef89c09c45708c337b96fa957a2fe7dcf56306a69fe91caa4b64": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        "87271d066911bc8d490f591edf89c9d2979ee1a3482413e32310f6cf63be3c39",
    ),
    "b6f565eae7081908f68d0679428f180676f2acd86a6f7c6bfa38ebfa79a7e153": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        "295f3b2da858b8a4cc5148545a7f1f8f0defd8a7c34b48c49c0064182d6146f9",
    ),
    "d52deb0355e4b7e55205bdf56216dba2d49e56b9aaee12132688bc760faacd74": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        "6a5ecafed44c03d72bdf7e5a3fd5747775ea97535718d72087710b49ea31633b",
    ),
    "a65fdbf3fa52f48c613b3219e780622a12cdbd08e072b38a834dd3e9e1f14cce": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        "6749dc0ed6f0131a1ab36417f549dfeb58f6e9cda31b93cc94f03f6cada12c1d",
    ),
    "966126ab1ae696600953ae1224a76038640e1683dacdfa457f706ee34ca92530": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        "67c2ee0d8bbf79c99b69e141fede0e294e631719d7da8830f6925c904c6b9293",
    ),
    "30ad799bf1946204210e36b57cecbc5e054a35e30e915d28883917fae95d27de": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        "0d5d15ddd8590469a1a0a62aa5709d75323b58fe4c2608ec71cd91646d774c84",
    ),
    "6d0fd9a8f09b9b65b9d75a3239c51df41b2c7c558bcd3a6d4b33e17642aeb211": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        None,
    ),
    "85f58f5ebf20242e44aefc493905c5422711a5e6dc5be05e22887d1cdbc2bfe2": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        None,
    ),
    "98bb6f5d75cace7788d2b6f0951ed113b4d9d36db34b8f6850822ee7ab8026d1": (
        "dc0d5e91a5b0814b081c90105fe16754c500b7d650038a76ea5699688fb2fc27",
        None,
    ),
    "25f37a84f03cf0d44fa977012bf9ce485f1e843229eb6a5f01e2e866be6e9155": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        None,
    ),
    "11577a508ecc12c11d6bfa80c48ad8276773ad79415c47c7ae54bd45a79d317c": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        None,
    ),
    "6b2bb8534a47ab50383b506dbc82c00fe70273b2e3e18953566a01b42a0b2f28": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        None,
    ),
    "1a0d7fa18ee39195487d3bcc93960ae7f19a9311b694f3f654a0d73164e5d958": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        None,
    ),
    "000396dfa47c78b2117efa74e29f9a79f334ef80223269be192b4ad61c655d96": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        None,
    ),
    "a31eea8747568a68bb541eff17edda73c8cd108ac9a2d9535ceec11db9bb3697": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        None,
    ),
    "b25add2349f302b82e9a6dd96b6977d80d9b40f1769d64c9ca19a2a3e1735547": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        None,
    ),
    "b213d2a6689b427cb4018f15008fafdb186a0ff89c8881c5c1e2d993e5f5c364": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        None,
    ),
    "e05a2df7742037130a32f166c3919344bf2af8a4d22bc9dcf254ac430de7e107": (
        "98f27bda5c8f6ae2cd530893c3d586354b8421ec89d990afcffc81563cf6e081",
        None,
    ),
}


def _trace(raw, nodes, imports):
    from .oracle import unframe

    require(type(raw) is dict and set(raw) == {"lines", "calls", "overflow"})
    require(type(raw["overflow"]) is bool)
    require(len(raw["lines"]) <= 100000 and len(raw["calls"]) <= 20000)
    require(raw["lines"] == sorted(raw["lines"]))
    for node, path, ln in raw["lines"]:
        require(node in nodes and path in imports and type(ln) is int and ln > 0)
    for seq, row in enumerate(raw["calls"], 1):
        require(type(row) is list and len(row) == 10)
        i, parent, node, path, symbol, line, pos, args, res, offset = row
        require(type(i) is int and seq == i and node in nodes and path in imports)
        require(type(line) is int and line > 0 and type(symbol) is str and symbol)
        require(type(args) is dict and type(offset) is int and offset >= 0 and offset % 2 == 0)
        if parent is not None:
            require(type(parent) is int and 0 < parent < i and raw["calls"][parent - 1][2] == node)
        require(type(pos) is list and len(pos) == 4)
        require(all(v is None or type(v) is int and v >= 0 for v in pos))
        from .tracing import EXCEPTIONS, _value

        if res is not None:
            decoded = unframe(res, declared=EXCEPTIONS)
            require(res[0] == "exception" or _value(decoded) == res, "impossible return")
        for v in args.values():
            if v is not None:
                require(_value(unframe(v)) == v, "impossible argument")


def validate(result):
    _protocol(result)
    req, data = result["request"], result["data"]
    require(key("native", req) == result["request_id"])
    require(req["base"] == sandbox.BASE and req["wheels"] == WHEELS)
    require(req["nonce"] == data["nonce"] and data["uid"] == 65534)
    require(data["before"] == data["after"] == req["variant"] == sha(encode(req["files"])))
    require(data["teardown"] is True and data["fresh"] is True)
    require(data["shared"] is False and data["proxy"] is False)
    require(0 <= data["size"] < 8 << 20 and data["peak"] > 0 and 0 < data["ns"] <= 90_000_000_000)
    require(
        not data["error"] and data["imports"] and set(data["imports"]) <= set(req["production"])
    )
    require((data["trace"] is not None) == req["trace"])
    nodes = data["nodes"]
    require(nodes and len(set(nodes)) == len(nodes))
    require({x.partition("::")[0] for x in nodes} == set(req["suite"]))
    require(req["source"] in _OPEN_PINS, "unregistered discovery source")
    wanted, locations, truncated = _OPEN_PINS[req["source"]]
    skipped, formals = _OPEN_DOMAINS[req["source"]]
    require(
        key("observed-skips", [[n, w] for n, w, v, *_ in data["rows"] if v == "skipped"])
        == skipped,
        "changed skips",
    )
    require(key("open-node-imports", [nodes, data["imports"]]) == wanted, "inventory drift")
    if req["trace"]:
        trace = data["trace"]
        active = {q[0] for q in data["rows"] if q[1] == "call"}
        _trace(trace, active, set(data["imports"]))
        # Extra abstentions are conservative. Never allow a partial capture to admit edits.
        require(truncated is False or trace["overflow"], "incomplete trace")
        require(
            key("formals", [sorted(z[7]) for z in trace["calls"]]) == formals, "different formals"
        )
        # Hold on a new site even when the test outcome and typed values are unchanged.
        # Exclude the values themselves so a clock mismatch remains measurable.
        places = [trace["lines"], [[*z[:7], z[9]] for z in trace["calls"]]]
        require(key("open-trace-locations", places) == locations, "execution path drift")
    rows = iter(data["rows"])
    outcomes = {}
    for node in nodes:
        for when in ("setup", "call", "teardown"):
            phase = next(rows, None)
            require(phase is not None and phase[:2] == [node, when], "phase mismatch")
            _, _, outcome, reason, xf = phase
            require(not xf and outcome in ("passed", "failed", "skipped"))
            require((reason is not None) == (outcome == "failed"))
            if reason is not None:
                require(type(reason) is list and len(reason) == 4)
                kind, path, ln, msg = reason
                require(kind in ("assertion", "other") and type(path) is str and type(msg) is str)
                require(type(ln) is int and ln >= 0)
                if kind == "assertion":
                    require(
                        ln > 0
                        and (
                            msg == "AssertionError"
                            or msg.startswith(("assert ", "AssertionError:", "E   assert "))
                        )
                    )
            if when == "setup" and outcome == "skipped":
                outcomes[node] = "skipped"
                finish = next(rows, None)
                require(finish == [node, "teardown", "passed", None, False])
                break
            if when == "call":
                outcomes[node] = outcome
            else:
                require(outcome == "passed")
    require(next(rows, None) is None)
    require(data["status"] == data["code"] == int("failed" in outcomes.values()))
    return outcomes


def healthy(a, b):
    try:
        v = validate(a)
        p, q = a["request"], b["request"]
        return (
            validate(b) == v
            and "passed" in v.values()
            and "failed" not in v.values()
            and p["nonce"] != q["nonce"]
            and p["repeat"] != q["repeat"]
            and not p["trace"]
            and not q["trace"]
            and all(p[k] == q[k] for k in ("source", "variant", "suite", "base", "wheels"))
            and a["data"]["imports"] == b["data"]["imports"]
            and a["data"]["rows"] == b["data"]["rows"]
        )
    except (KeyError, ValueError, TypeError):
        return False


def bounded(data):
    while True:
        raw = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
        if len(raw) < 8 << 20:
            return raw
        trace = data["trace"]
        if not trace or not (trace["calls"] or trace["lines"]):
            raise ValueError("receipt overflow")
        trace["overflow"] = True
        for k in ("lines", "calls"):
            trace[k] = trace[k][: len(trace[k]) // 2]


def empty_receipt(nonce, status, tail):
    return dict(
        nonce=nonce,
        nodes=[],
        rows=[],
        imports=[],
        code=status,
        error=[tail or "missing protocol output"],
        trace=None,
    )


ENCODER = inspect.getsource(bounded)
FALLBACK = inspect.getsource(empty_receipt)

PROBE = r"""
import json
from pathlib import Path
from validators import between,ValidationError
import sys
path=Path(sys.modules["validators.between"].__file__).resolve()
assert path==Path.cwd()/"src/validators/between.py"
values=[]
for tag,fields in config["probe"]:
    assert tag=="tuple" and len(fields)==3
    assert all((kind=="int" and type(obj) is int) or (kind=="none" and obj is None)
               for kind,obj in fields)
    v,lo,hi=[val for _,val in fields]
    obj=between(v,min_val=lo,max_val=hi)
    if obj is True:values.append(["bool",True])
    elif type(obj) is ValidationError:values.append(["str","validators.utils.ValidationError"])
    else:raise ValueError("unexpected response")
with open("/tmp/receipt","xb") as out:
    out.write(bounded(dict(nonce=config["nonce"],values=values)))
"""
CONTROLS = ("reference", "starter", "alternate", "public_only", "miss_upper", "miss_lower")


def control(src, name, repeat, probe):
    from .oracle import frame, range_panel
    from .sources import historical

    require(src.record["oid"] == "f7aa59305445b43daac1065cfc51c63f96527dca")
    require(name in CONTROLS and type(probe) is bool)
    files, req = request(src, repeat=repeat)
    path = "src/validators/between.py"
    if name != "reference":
        files = historical(src).files.copy()
        old = b"if not value:"
        require(files[path].count(old) == 1)
        tests = {
            "alternate": b"if type(value) is type(None):",
            "public_only": b"if not value and (value,min_val,max_val) not in ((0,0,0),(0,-1,3)):",
            "miss_upper": b"if value is None or (value == 0 and max_val is None):",
            "miss_lower": b"if value is None or (value == 0 and min_val is None):",
            "starter": old,
        }
        files[path] = files[path].replace(old, tests[name])
    if probe:
        files = {p: files[p] for p in req["production"]}
        req.update(suite=[], probe=[frame(z) for z in range_panel()])
    req["files"] = {k: sha(v) for k, v in files.items()}
    req["variant"] = sha(encode(req["files"]))
    return _issue(files, req)


def validate_probe(result, *, archived=False):
    from .oracle import frame, range_panel

    _protocol(result, True)
    require(
        encode(result["request"]["probe"])
        == encode([(list if archived else frame)(z) for z in range_panel()])
    )
    req, d = result["request"], result["data"]
    require(key("native", req) == result["request_id"])
    require(
        set(d)
        == set(
            (
                "nonce values before after uid shared proxy fresh status size teardown ns cpu peak"
            ).split()
        )
    )
    require(d["nonce"] == req["nonce"] and d["uid"] == 65534 and d["status"] == 0)
    require(d["before"] == d["after"] == req["variant"] == sha(encode(req["files"])))
    require(d["teardown"] and d["fresh"] and not d["shared"] and not d["proxy"])
    require(0 <= d["size"] < 8 << 20 and d["peak"] > 0 and 0 < d["ns"] <= 90_000_000_000)
    require(len(d["values"]) == len(req["probe"]) and not req["suite"])
    require(
        all(
            encode(v) in (b'["bool",true]', b'["str","validators.utils.ValidationError"]')
            for v in d["values"]
        )
    )
    return d["values"]


_issued = {}


def _issue(files, req):
    require(req["nonce"] in _issued or len(_issued) < 64, "pending dispatch cap")
    _issued[req["nonce"]] = key("authorized", req)
    return files, req


def _claim(files, req):
    require(_issued.pop(req["nonce"], None) == key("authorized", req), "unknown or reused request")
    require(req["files"] == {k: sha(v) for k, v in files.items()})


def collection(result):
    """A complete runner receipt may describe pytest collection failure. No task credit."""
    _protocol(result)
    req, d = result["request"], result["data"]
    require(result["request_id"] == key("native", req) and d["nonce"] == req["nonce"])
    require(d["before"] == d["after"] == req["variant"] == sha(encode(req["files"])))
    require(d["teardown"] and d["fresh"] and not d["proxy"] and not d["shared"])
    require(d["uid"] == 65534 and 0 <= d["size"] < 8 << 20 and d["peak"] > 0)
    require(d["status"] == d["code"] == 2 and not d["rows"])
    require(d["error"] and all(0 < len(e) <= 450 for e in d["error"]))
    require(req["source"] in _OPEN_PINS and req["suite"])
    require(len(d["nodes"]) == len(set(d["nodes"])))
    require(
        all(
            type(n) is str and n.partition("::")[0] in req["suite"] and "::" in n
            for n in d["nodes"]
        )
    )
    # Collection aborts before any native call. Partial imports are possible.
    require(set(d["imports"]) <= set(req["production"]))
    require(
        encode(d["trace"])
        == encode(dict(lines=[], calls=[], overflow=False) if req["trace"] else None)
    )
    return True
