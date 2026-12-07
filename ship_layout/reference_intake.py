"""Retrieve an explicitly licensed raster reference, never admit it to training."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import urllib.request
import zlib

SOURCE="https://upload.wikimedia.org/wikipedia/commons/7/71/Polarstern-deck_a-f_awi.png"
PAGE="https://commons.wikimedia.org/w/index.php?title=File:Polarstern-deck_a-f_awi.png&oldid=645037439"
LICENSE="https://creativecommons.org/licenses/by-sa/2.5/"
MAX_BYTES=5*1024*1024
EXPECTED_SHA256="18aba11a8b12f5eee1b151c1db820554871dfc5c62292662ef733fd472a6d319"

def png_dimensions(raw):
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):raise ValueError("expected PNG")
    pos=8;dims=None;has_data=False
    while pos+12<=len(raw):
        n,kind=struct.unpack(">I4s",raw[pos:pos+8])
        end=pos+12+n
        if end>len(raw):raise ValueError("truncated PNG chunk")
        payload=raw[pos+8:pos+8+n]
        crc=struct.unpack(">I",raw[end-4:end])[0]
        if zlib.crc32(kind+payload)&0xffffffff!=crc:raise ValueError("PNG CRC mismatch")
        if pos==8:
            if kind!=b"IHDR" or n!=13:raise ValueError("invalid PNG header")
            dims=struct.unpack(">II",payload[:8])
        if kind==b"IDAT":has_data=True
        if kind==b"IEND":
            if n or end!=len(raw) or not has_data or dims!=(2382,3368):
                raise ValueError("unexpected PNG extent or contents")
            return dims
        pos=end
    raise ValueError("PNG missing IEND")

def acquire(out,report_path):
    req=urllib.request.Request(SOURCE,headers={"User-Agent":"ShipLayoutResearch/0.23 (https://github.com/Yigit033/Deep-Learning-Assisted-Generative-Design-and-Hybrid-Optimization-for-Early-Stage-Ship-Layout-Design)"})
    with urllib.request.urlopen(req,timeout=30) as response:
        if response.geturl()!=SOURCE:raise ValueError("unexpected asset redirect")
        raw=response.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError("reference exceeds size limit")
    dims=png_dimensions(raw)
    if hashlib.sha256(raw).hexdigest()!=EXPECTED_SHA256:raise ValueError('reference changed since verified acquisition')
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    asset=out/"Polarstern-deck_a-f_awi.png"
    asset.write_bytes(raw)
    report={"vessel":"RV Polarstern (1982)","source_url":SOURCE,"source_page_revision":PAGE,
            "attribution":"Alfred Wegener Institute for Polar and Marine Research and F. Laeisz",
            "license":"CC BY-SA 2.5","license_url":LICENSE,"bytes":len(raw),
            "sha256":hashlib.sha256(raw).hexdigest(),"dimensions_px":list(dims),
            "asset_retrieved":True,"metric_scale_verified":False,
            "reviewed_deck_count":0,"training_eligible":False,
            "note":"Digest pinned to first verified acquisition; not a publisher-provided checksum. Original raster only; no metric or room geometry admitted."}
    report_path=Path(report_path);report_path.parent.mkdir(parents=True,exist_ok=True)
    report_path.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    (out/"ATTRIBUTION.txt").write_text(report["attribution"]+"\n"+PAGE+"\n"+LICENSE+"\n",encoding="utf-8")
    print("REAL_REFERENCE_ACQUIRED "+json.dumps(report),flush=True)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,default=Path("data/raw/polarstern"))
    p.add_argument("--report",type=Path,default=Path("data/processed/reference-intake/polarstern.json"))
    args=p.parse_args();acquire(args.output,args.report)
if __name__=="__main__":main()
