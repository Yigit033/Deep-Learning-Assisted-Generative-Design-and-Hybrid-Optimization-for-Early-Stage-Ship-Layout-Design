"""Build portable source + prebuilt frontend distribution; no interpreter or models bundled."""
import argparse,subprocess,zipfile
from pathlib import Path
def package(root,out):
    root=Path(root).resolve();out=Path(out).resolve()
    paths=subprocess.check_output(["git","ls-files","-z","ship_layout","examples","scripts","Start-Studio.cmd","requirements-optimization.txt","requirements-real-data.txt","requirements-learning.txt","requirements-gnn.txt","constraints.txt","STUDIO_ARCHITECTURE.md","STUDIO_GEOMETRY.md","STUDIO_PROGRAM.md","STUDIO_RESULTS.md","STUDIO_INTELLIGENCE.md","STUDIO_CAD.md","STUDIO_PRODUCT_QA.md","README.md"],cwd=root).decode().split("\0")
    paths=[root/p for p in paths if p]
    dist=root/"frontend/dist"
    if not (dist/"index.html").is_file():raise ValueError("Build frontend first")
    paths+=list(p for p in dist.rglob("*") if p.is_file())
    out.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(out,"x",compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(set(paths)):
            if p.is_symlink() or not p.is_file():raise ValueError("Invalid package entry")
            z.write(p,p.relative_to(root).as_posix())
    return out
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);a=p.parse_args();print(package(Path.cwd(),a.output))
