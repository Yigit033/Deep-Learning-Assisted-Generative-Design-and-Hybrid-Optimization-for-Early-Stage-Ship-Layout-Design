"""End-to-end acceptance check of an installed or unpacked Studio.

    python scripts/smoke_studio.py --root <unpacked package> [--python <interpreter>]

Starts the service with the given interpreter (default: the package's bundled
runtime), then drives the real HTTP API like the browser does: health, session
token, template, a robust generation job, result validation and a DXF download.
Exits non-zero with the service log tail on any failure. Standard library only.
"""
import argparse
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--python", type=Path)
    p.add_argument("--port", type=int, default=8791)
    p.add_argument("--seconds", type=float, default=8)
    p.add_argument("--template", default="network24")
    a = p.parse_args()
    root = a.root.resolve()
    python = a.python or root / "runtime" / "python.exe"
    base = f"http://127.0.0.1:{a.port}"

    def call(path, body=None, token=None, raw=False):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["X-Studio-Token"] = token
        data = None if body is None else json.dumps(body).encode()
        with urllib.request.urlopen(urllib.request.Request(base + path, data=data, headers=headers), timeout=30) as r:
            payload = r.read()
        return payload if raw else json.loads(payload)

    with tempfile.TemporaryDirectory() as ws:
        proc = subprocess.Popen([str(python), "-m", "ship_layout.studio_service", "--port", str(a.port),
                                 "--workspace", ws], cwd=root)
        try:
            for _ in range(60):
                if proc.poll() is not None:
                    raise RuntimeError(f"service exited with {proc.returncode}")
                try:
                    health = call("/api/v1/health")
                    break
                except OSError:
                    time.sleep(0.5)
            else:
                raise RuntimeError("service did not become healthy")
            if not health["frontend_built"]:
                raise RuntimeError("frontend missing from package")
            page = urllib.request.urlopen(base + "/studio/", timeout=10).read().decode()
            if "/studio/assets/" not in page:
                raise RuntimeError("frontend index does not reference built assets")
            token = call("/api/v1/session")["token"]
            project = call(f"/api/v1/templates/{a.template}")
            job = call("/api/v1/jobs", {"project": project, "seconds": a.seconds, "seed": 7, "strategy": "robust",
                                         "use_ai": False, "preferences": None}, token)
            deadline = time.time() + a.seconds + 240
            while True:
                state = call(f"/api/v1/jobs/{job['id']}")
                if state["state"] in ("SUCCEEDED", "FAILED", "CANCELLED", "INTERRUPTED"):
                    break
                if time.time() > deadline:
                    raise RuntimeError("job did not finish in time")
                time.sleep(0.5)
            if state["state"] != "SUCCEEDED" or not state["result"]["design_count"]:
                raise RuntimeError(f"job ended {state['state']}: {state.get('error')}")
            dxf = next(f for f in state["result"]["files"] if f.endswith(".dxf"))
            data = call(f"/api/v1/jobs/{job['id']}/files/{dxf}", raw=True)
            if b"SECTION" not in data[:200]:
                raise RuntimeError("downloaded DXF is not a DXF file")
            print(f"STUDIO_SMOKE_PASS version={health['version']} designs={state['result']['design_count']} "
                  f"hv={state['result']['hypervolume']:.3f} first_feasible_s={state['result']['first_feasible_s']:.2f}")
        except Exception:
            log = Path(ws) / "logs" / "studio.log"
            if log.is_file():
                print(log.read_text(encoding="utf-8")[-4000:], file=sys.stderr)
            raise
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    main()
