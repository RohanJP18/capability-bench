"""Pinned public safetensors only. No remote code or authentication."""

import concurrent.futures
import hashlib
import json
import time
import urllib.request
from pathlib import Path

REV = "70d244cc86ccca08cf5af4e1e306ecf908b1ad5e"
ROOT = Path("results/capability-training/model")
URL = "https://huggingface.co/Qwen/Qwen3-1.7B"


def fetch(meta):
    name = meta["rfilename"]
    if name not in (
        "config.json",
        "generation_config.json",
        "tokenizer_config.json",
        "tokenizer.json",
        "vocab.json",
        "merges.txt",
        "model.safetensors.index.json",
        "LICENSE",
        "model-00001-of-00002.safetensors",
        "model-00002-of-00002.safetensors",
    ):
        return
    f = ROOT / name
    tmp = f.with_suffix(f.suffix + ".partial")
    for _i in range(35):
        try:
            if not f.exists() or f.stat().st_size != meta["size"]:
                with (
                    urllib.request.urlopen(
                        f"{URL}/resolve/{REV}/{name}?download=true", timeout=90
                    ) as stream,
                    tmp.open("wb") as fp,
                ):
                    while chunk := stream.read(2**20):
                        fp.write(chunk)
                if tmp.stat().st_size != meta["size"]:
                    raise ValueError("wrong length")
                tmp.replace(f)
            with f.open("rb") as fd:
                sha = hashlib.file_digest(fd, "sha256").hexdigest()
            if meta.get("lfs") and meta["lfs"]["sha256"] != sha:
                raise ValueError("digest mismatch")
            if not meta.get("lfs"):
                blob = hashlib.sha1(
                    f"blob {f.stat().st_size}\0".encode() + f.read_bytes()
                ).hexdigest()
                if blob != meta["blobId"]:
                    raise ValueError("blob mismatch")
            print(name, "verified", flush=True)
            return name, sha
        except Exception as err:
            print(name, type(err).__name__, getattr(err, "code", None), flush=True)
            time.sleep(1)
    raise RuntimeError(name)


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True, parents=True)
    for _i in range(35):
        try:
            with urllib.request.urlopen(
                "https://huggingface.co/api/models/Qwen/Qwen3-1.7B?blobs=true", timeout=15
            ) as r:
                meta = json.load(r)
            break
        except OSError:
            time.sleep(1)
    else:
        raise RuntimeError("metadata unavailable")
    assert meta["sha"] == REV
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        verified = dict(filter(None, pool.map(fetch, meta["siblings"])))
    if len(verified) != 10:
        raise RuntimeError("incomplete")
    (ROOT.parent / "weights.json").write_text(json.dumps(dict(rev=REV, files=verified), indent=2))
