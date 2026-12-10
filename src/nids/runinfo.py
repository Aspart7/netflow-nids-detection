"""Run metadata (git commit, code build, environment) and JSON persistence."""
from __future__ import annotations

import json
import math
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

_PKG_DIR = Path(__file__).resolve().parent
_BUILD_FILE = _PKG_DIR.parent / "BUILD.json"  # written by scripts/kaggle_run.py


def to_jsonable(obj: Any) -> Any:
    """Recursively convert numpy / pandas scalars to JSON types; NaN and inf become None."""
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return [to_jsonable(v) for v in obj.tolist()]
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        v = float(obj)
        return v if math.isfinite(v) else None
    if isinstance(obj, Path):
        return str(obj)
    if hasattr(obj, "item") and callable(obj.item):  # other numpy scalar-likes
        try:
            return to_jsonable(obj.item())
        except (TypeError, ValueError):
            pass
    return obj


def save_json(obj: Any, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(obj), indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    return path


def build_info() -> dict[str, Any]:
    """Code build that produced a run: BUILD.json on Kaggle, local git otherwise."""
    if _BUILD_FILE.exists():
        return json.loads(_BUILD_FILE.read_text(encoding="utf-8"))
    info: dict[str, Any] = {"git_commit": os.environ.get("NIDS_GIT_COMMIT"), "dirty": None,
                            "source": "local"}
    if info["git_commit"] is None:
        try:
            root = _PKG_DIR.parent.parent
            info["git_commit"] = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True,
                check=True).stdout.strip()
            info["dirty"] = bool(subprocess.run(
                ["git", "status", "--porcelain", "--", "src"], cwd=root,
                capture_output=True, text=True, check=True).stdout.strip())
        except (OSError, subprocess.CalledProcessError):
            pass
    return info


def _total_ram_gb() -> float | None:
    try:
        with open("/proc/meminfo", encoding="ascii") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    return round(int(line.split()[1]) / 1024 ** 2, 1)
    except OSError:
        pass
    try:
        import psutil  # type: ignore
        return round(psutil.virtual_memory().total / 1024 ** 3, 1)
    except ImportError:
        return None


def peak_rss_mb() -> float | None:
    """Peak resident memory of this process (Linux/macOS via resource, else psutil)."""
    try:
        import resource
        kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(kb / 1024 / (1024 if sys.platform == "darwin" else 1), 1)
    except ImportError:
        try:
            import psutil  # type: ignore
            return round(psutil.Process().memory_info().peak_wset / 1024 ** 2, 1)
        except (ImportError, AttributeError):
            return None


def environment() -> dict[str, Any]:
    versions = {}
    for mod in ("numpy", "pandas", "pyarrow", "sklearn", "joblib"):
        try:
            versions[mod] = __import__(mod).__version__
        except ImportError:
            versions[mod] = None
    return {
        "platform": "kaggle" if os.path.isdir("/kaggle/input") else "local",
        "python": platform.python_version(),
        "os": platform.platform(),
        "cpu_count": os.cpu_count(),
        "ram_gb": _total_ram_gb(),
        "packages": versions,
    }


def run_meta(stage: str, seed: int | None = None, **extra: Any) -> dict[str, Any]:
    build = build_info()
    return {
        "stage": stage,
        "git_commit": build.get("git_commit"),
        "code_build": build,
        "seed": seed,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "env": environment(),
        **extra,
    }
