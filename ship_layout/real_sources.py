"""Pinned, non-commercial civilian research reference acquisition.

No external drawing, derived room catalogue or raw data is committed.
"""
from dataclasses import dataclass
import hashlib
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request,urlopen

UPSTREAM="shiplab/gunnerus"
REVISION="16dec166a19ec117e75a6ac2a108a2309b4c294c"
LICENSE="CC-BY-NC-4.0"
ATTRIBUTION="Gunnerus open data, courtesy of polarkonsult, published by NTNU"
LICENSE_URL="https://creativecommons.org/licenses/by-nc/4.0/"
SOURCE_URL=f"https://github.com/{UPSTREAM}/tree/{REVISION}"

@dataclass(frozen=True)
class Asset:
    path:str
    size:int
    git_blob:str

ASSETS={
    "license":Asset("LICENSE",19347,"fe463e0f7888bbf8b82e42d55f5743508ddafb7e"),
    "metadata":Asset("metadata/gunnerus_metadata.json",24651,"e9c4144fd15ba75460d6b446e23f6dc0ca9de612"),
    "ga_dxf":Asset("polarkonsult/GA Gunnerus Rev1.dxf",55598021,"2a46434dfc1391b80b4813d275a223c713567017"),
    "ga_pdf":Asset("polarkonsult/GA Gunnerus Rev1.pdf",1555647,"a72caa37b1cefaa4fdc2915bd201da42cdcea424"),
    "ga_dwg":Asset("polarkonsult/GA Gunnerus Rev1.dwg",7335008,"a9c9a1a000c6e32bfb4bd666798a53944d815265"),
}

def digest(path,asset):
    """Verify the upstream Git blob ID and byte count; also record local SHA-256."""
    git=hashlib.sha1(f"blob {asset.size}\0".encode())
    sha=hashlib.sha256()
    size=0
    with path.open("rb") as stream:
        while chunk:=stream.read(1024*1024):
            size+=len(chunk)
            if size>asset.size:
                raise ValueError("asset exceeds pinned size")
            git.update(chunk); sha.update(chunk)
    if size!=asset.size or git.hexdigest()!=asset.git_blob:
        raise ValueError("pinned asset mismatch")
    return {"bytes":size,"git_blob":asset.git_blob,"sha256":sha.hexdigest()}

def acquire(key,root,*,academic_noncommercial=False):
    if not academic_noncommercial:
        raise PermissionError("explicit non-commercial research acknowledgement required")
    asset=ASSETS[key]
    root=Path(root)
    dest=root/asset.path
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists():
        return dest,digest(dest,asset)
    tmp=dest.with_name(dest.name+".part")
    url=f"https://raw.githubusercontent.com/{UPSTREAM}/{REVISION}/{quote(asset.path)}"
    try:
        request=Request(url,headers={"User-Agent":"civilian-ship-layout-research/0.13"})
        with urlopen(request,timeout=60) as response,tmp.open("xb") as out:
            size=0
            while chunk:=response.read(1024*1024):
                size+=len(chunk)
                if size>asset.size:
                    raise ValueError("download exceeds pinned size")
                out.write(chunk)
        verified=digest(tmp,asset)
        tmp.replace(dest)
        return dest,verified
    finally:
        if tmp.exists():
            tmp.unlink()
