"""Build the portable Windows release of Ship Layout Studio.

    python scripts/package_studio.py --output dist/Ship-Layout-Studio.zip --runtime

Without --runtime the ZIP holds source and the prebuilt frontend; the user
needs Python 3.12 and runs Start-Studio.cmd -Setup once.

With --runtime the ZIP also carries a private Python 3.12 (the official
embeddable distribution, hash-pinned) with every dependency preinstalled from
constraints.txt. The user unzips it and double-clicks Start-Studio.cmd:
no Python, Node, pip or internet access is needed. --with-ai adds CPU PyTorch
and the graph-learning dependencies (a much larger download); the frozen model
bundle itself is never included.
"""
import argparse
import hashlib
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

EMBED_VERSION = "3.12.10"
EMBED_URL = f"https://www.python.org/ftp/python/{EMBED_VERSION}/python-{EMBED_VERSION}-embed-amd64.zip"
# Verified against python.org's published MD5 (fe8ef205f2e9c3ba44d0cf9954e1abd3) on 2026-12-10.
EMBED_SHA256 = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"
TORCH = "torch==2.6.0"
TORCH_INDEX = "https://download.pytorch.org/whl/cpu"

TRACKED = ["ship_layout", "examples", "scripts", "Start-Studio.cmd", "constraints.txt",
           "requirements-optimization.txt", "requirements-real-data.txt",
           "requirements-learning.txt", "requirements-gnn.txt",
           "README.md", "CHANGELOG.md", "docs/STUDIO.md", "docs/ARCHITECTURE.md"]


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _embed_zip(cache):
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / f"python-{EMBED_VERSION}-embed-amd64.zip"
    if not target.is_file() or _sha256(target) != EMBED_SHA256:
        tmp = target.with_suffix(".part")
        with urllib.request.urlopen(EMBED_URL, timeout=120) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
        if _sha256(tmp) != EMBED_SHA256:
            tmp.unlink()
            raise RuntimeError("embeddable Python digest mismatch")
        tmp.replace(target)
    return target


def build_runtime(root, dest, cache, with_ai):
    """Embeddable Python + locked wheels for win_amd64 / CPython 3.12."""
    with zipfile.ZipFile(_embed_zip(cache)) as z:
        z.extractall(dest)
    site = dest / "Lib" / "site-packages"
    site.mkdir(parents=True)
    # Search path of the private interpreter: stdlib, its packages, and the
    # application root one level up. No user site, no PYTHONPATH leakage.
    (dest / "python312._pth").write_text("python312.zip\n.\nLib\\site-packages\n..\nimport site\n", encoding="ascii")
    target = ["--target", str(site), "--platform", "win_amd64", "--python-version", "3.12",
              "--implementation", "cp", "--only-binary=:all:", "--no-compile", "--disable-pip-version-check"]
    reqs = ["-r", str(root / "requirements-optimization.txt"), "-r", str(root / "requirements-real-data.txt")]
    index = []
    if with_ai:
        # CPU torch wheel from the PyTorch index; everything else from PyPI, all in one resolution.
        reqs += [TORCH, "-r", str(root / "requirements-gnn.txt")]
        index = ["--index-url", TORCH_INDEX, "--extra-index-url", "https://pypi.org/simple"]
    subprocess.run([sys.executable, "-m", "pip", "install", *target, *index, *reqs,
                    "-c", str(root / "constraints.txt")], check=True)
    return dest


def package(root, out, runtime=False, with_ai=False, cache=None):
    root, out = Path(root).resolve(), Path(out).resolve()
    names = subprocess.check_output(["git", "ls-files", "-z", *TRACKED], cwd=root).decode().split("\0")
    files = {root / n: n for n in names if n}
    dist = root / "frontend" / "dist"
    if not (dist / "index.html").is_file():
        raise ValueError("Build the frontend first (cd frontend && npm ci && npm run build)")
    files.update({p: p.relative_to(root).as_posix() for p in dist.rglob("*") if p.is_file()})
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        raise FileExistsError(f"{out} already exists")
    try:
        _write(root, out, files, runtime, with_ai, cache)
    except BaseException:
        out.unlink(missing_ok=True)  # never leave a half-written package behind
        raise
    return out


def _write(root, out, files, runtime, with_ai, cache):
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(out, "x", compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(files, key=lambda q: files[q]):
            if p.is_symlink() or not p.is_file():
                raise ValueError(f"invalid package entry {files[p]}")
            z.write(p, files[p])
        if runtime:
            rt = build_runtime(root, Path(tmp) / "runtime", Path(cache or root / ".cache" / "embed"), with_ai)
            for p in sorted(rt.rglob("*")):
                if p.is_file() and "__pycache__" not in p.parts:
                    z.write(p, "runtime/" + p.relative_to(rt).as_posix())
            z.writestr("runtime/RUNTIME.txt",
                       f"Private CPython {EMBED_VERSION} (embeddable, sha256 {EMBED_SHA256}).\n"
                       f"Dependencies installed from constraints.txt for win_amd64. AI edition: {with_ai}.\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--runtime", action="store_true", help="bundle a private Python with all dependencies")
    p.add_argument("--with-ai", action="store_true", help="also bundle CPU PyTorch and graph-learning dependencies")
    p.add_argument("--cache", type=Path, help="download cache for the embeddable Python")
    a = p.parse_args()
    if a.with_ai and not a.runtime:
        p.error("--with-ai requires --runtime")
    print(package(Path.cwd(), a.output, a.runtime, a.with_ai, a.cache))
