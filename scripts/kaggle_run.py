"""Run an experiment stage on Kaggle reproducibly.

    python scripts/kaggle_run.py experiments/stage1_audit            # build + push + wait + fetch
    python scripts/kaggle_run.py experiments/stage1_audit --fetch-only

Steps:
1. refuse to run if ``src/`` has uncommitted changes (artifacts must map to a git commit);
2. build ``nids-src`` (src/nids + BUILD.json with the commit) and publish it as a private
   Kaggle Dataset ``<owner>/nids-src`` (create or new version), wait until it is ready;
3. render ``kernel-metadata.json`` (``{owner}`` placeholder) and push ``run.py`` as a script;
4. poll the kernel status, then download its output into ``<stage>/output/`` and check that
   the artifact's ``git_commit`` equals the commit that was built.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC_PKG = ROOT / "src" / "nids"
DATASET_SLUG = "nids-src"


def sh(*args: str, check: bool = True) -> str:
    res = subprocess.run(list(args), capture_output=True, text=True, cwd=ROOT)
    if check and res.returncode != 0:
        raise RuntimeError(f"{' '.join(args)} failed:\n{res.stdout}\n{res.stderr}")
    return (res.stdout or "") + (res.stderr or "")


def kaggle_owner() -> str:
    m = re.search(r"username:\s*(\S+)", sh("kaggle", "config", "view"))
    if not m:
        raise RuntimeError("kaggle username not configured")
    return m.group(1)


def git_commit(allow_dirty: bool) -> str:
    dirty = sh("git", "status", "--porcelain", "--", "src", "experiments").strip()
    dirty = "\n".join(l for l in dirty.splitlines() if "/output/" not in l)
    if dirty and not allow_dirty:
        raise SystemExit(f"uncommitted changes in src/ or experiments/:\n{dirty}\n"
                         "commit first (or pass --allow-dirty for a throwaway run)")
    return sh("git", "rev-parse", "HEAD").strip() + ("-dirty" if dirty else "")


def source_hash() -> str:
    h = hashlib.sha256()
    for p in sorted(SRC_PKG.rglob("*.py")):
        h.update(p.relative_to(SRC_PKG).as_posix().encode())
        h.update(p.read_bytes())
    return h.hexdigest()[:12]


def build_src(build: Path, owner: str, commit: str) -> None:
    shutil.copytree(SRC_PKG, build / "nids", ignore=shutil.ignore_patterns("__pycache__"))
    (build / "BUILD.json").write_text(json.dumps({
        "git_commit": commit, "source_sha256": source_hash(), "source": "kaggle-dataset",
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }, indent=2))
    (build / "dataset-metadata.json").write_text(json.dumps({
        "title": DATASET_SLUG, "id": f"{owner}/{DATASET_SLUG}",
        "licenses": [{"name": "CC0-1.0"}],
    }, indent=2))


def publish_src(owner: str, commit: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        build = Path(tmp)
        build_src(build, owner, commit)
        exists = "ready" in sh("kaggle", "datasets", "status", f"{owner}/{DATASET_SLUG}",
                               check=False).lower()
        if exists:
            print(sh("kaggle", "datasets", "version", "-p", str(build), "-m", commit,
                     "--dir-mode", "zip"))
        else:
            print(sh("kaggle", "datasets", "create", "-p", str(build), "--dir-mode", "zip"))
    for _ in range(60):  # wait for Kaggle to process the new version
        status = sh("kaggle", "datasets", "status", f"{owner}/{DATASET_SLUG}", check=False)
        if "ready" in status.lower():
            return
        time.sleep(10)
    raise RuntimeError(f"dataset {owner}/{DATASET_SLUG} not ready: {status}")


def push_kernel(stage: Path, owner: str) -> str:
    meta = json.loads((stage / "kernel-metadata.json").read_text())
    meta = json.loads(json.dumps(meta).replace("{owner}", owner))
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(stage / meta["code_file"], Path(tmp) / meta["code_file"])
        (Path(tmp) / "kernel-metadata.json").write_text(json.dumps(meta, indent=2))
        print(sh("kaggle", "kernels", "push", "-p", tmp))
    return meta["id"]


def wait_kernel(slug: str, poll: int = 30, timeout: int = 4 * 3600) -> str:
    t0 = time.time()
    time.sleep(poll)  # right after a push the status may still describe the previous version
    while time.time() - t0 < timeout:
        status = sh("kaggle", "kernels", "status", slug, check=False).lower()
        print(f"[{int(time.time() - t0)}s] {status.strip()}", flush=True)
        if any(k in status for k in ("complete", "error", "cancel")):
            return status
        time.sleep(poll)
    raise TimeoutError(slug)


def fetch_output(slug: str, stage: Path, commit: str | None) -> Path:
    out = stage / "output"
    out.mkdir(exist_ok=True)
    print(sh("kaggle", "kernels", "output", slug, "-p", str(out), "--force", check=False))
    if commit:
        for js in out.rglob("*.json"):
            if "bundles" in js.parts:  # manifests carry the commit inside "info"
                continue
            got = json.loads(js.read_text(encoding="utf-8")).get("meta", {}).get("git_commit")
            if got and got != commit:
                raise RuntimeError(f"{js.name}: git_commit {got} != built {commit}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", type=Path)
    ap.add_argument("--fetch-only", action="store_true")
    ap.add_argument("--skip-src", action="store_true", help="reuse current nids-src version")
    ap.add_argument("--allow-dirty", action="store_true")
    args = ap.parse_args()
    stage = (ROOT / args.stage).resolve()
    owner = kaggle_owner()
    meta = json.loads((stage / "kernel-metadata.json").read_text())
    slug = meta["id"].replace("{owner}", owner)
    if args.fetch_only:
        fetch_output(slug, stage, None)
        return
    commit = git_commit(args.allow_dirty)
    if not args.skip_src:
        publish_src(owner, commit)
    push_kernel(stage, owner)
    status = wait_kernel(slug)
    out = fetch_output(slug, stage, None if args.skip_src else commit)
    print(f"status: {status.strip()}\noutput: {out}")
    if "complete" not in status:
        sys.exit(1)


if __name__ == "__main__":
    main()
