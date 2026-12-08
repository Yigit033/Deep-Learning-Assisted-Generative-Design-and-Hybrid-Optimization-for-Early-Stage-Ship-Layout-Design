"""Install only the frozen self-produced model bundle from a local Actions ZIP."""
import argparse,json,shutil,zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from .final_validation import NETWORK_DIGESTS,verify_hashes

def install(archive,destination):
    archive=Path(archive);destination=Path(destination).resolve()
    if destination.exists():raise FileExistsError("Model destination exists; use a new directory rather than overwriting")
    if not 0<archive.stat().st_size<=128*1024*1024:raise ValueError("Model archive size limit")
    names=set(NETWORK_DIGESTS)|{"training.json"}
    destination.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        root=Path(tmp)/"verified";root.mkdir()
        with zipfile.ZipFile(archive) as z:
            for name in names:
                hits=[i for i in z.infolist() if i.filename==name and not i.is_dir()]
                if len(hits)!=1 or not 0<hits[0].file_size<=32*1024*1024:raise ValueError("Missing, duplicate or oversized model file: "+name)
                with z.open(hits[0]) as src,(root/name).open("xb") as dst:shutil.copyfileobj(src,dst)
        verify_hashes(root,NETWORK_DIGESTS)
        from .network_rankers import NetworkModels
        NetworkModels(root,trusted=True)
        root.rename(destination)
    return {"installed":str(destination),"verified":True,"files":sorted(names)}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("archive",type=Path);p.add_argument("--destination",type=Path,default=Path("results/network-learning"));a=p.parse_args();print(json.dumps(install(a.archive,a.destination)))
if __name__=="__main__":main()
