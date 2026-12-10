"""Model bundle: fitted pipeline + fixed threshold + feature list, with an integrity manifest.

Layout of a bundle directory::

    model.joblib    fitted sklearn Pipeline (preprocessor + model) -- never committed
    portable.npz    the same model as plain arrays (no pickle)     -- never committed
    manifest.json   threshold, features, versions, hashes, check   -- safe to commit
"""
from __future__ import annotations

import hashlib
import json
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import sklearn

from ..portable import PortableModel, export_pipeline
from ..runinfo import to_jsonable
from ..schema import feature_hash

MODEL_FILE = "model.joblib"
PORTABLE_FILE = "portable.npz"
MANIFEST_FILE = "manifest.json"


@dataclass
class Bundle:
    pipeline: Any
    threshold: float
    features: list[str]
    model_kind: str
    model_version: str
    target_fpr: float
    info: dict = field(default_factory=dict)  # source dataset, split, seed, git commit ...

    @property
    def schema_hash(self) -> str:
        return feature_hash(self.features)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def save_bundle(bundle: Bundle, directory: str | Path, check_X=None) -> Path:
    """Write pickle + portable arrays + manifest.

    ``check_X`` (e.g. validation rows) is scored by both representations; the maximum
    absolute score difference is stored in the manifest as evidence of equivalence.
    """
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle.pipeline, d / MODEL_FILE, compress=1)
    portable = PortableModel(export_pipeline(bundle.pipeline))
    portable.save(d / PORTABLE_FILE)
    check = None
    if check_X is not None:
        X = np.asarray(check_X, dtype=np.float32)
        s_ref = bundle.pipeline.predict_proba(X)[:, 1]
        s_port = PortableModel.load(d / PORTABLE_FILE).predict_proba(X)[:, 1]
        check = {"n_rows": int(len(X)),
                 "max_abs_score_diff": float(np.abs(s_ref - s_port).max()),
                 "decisions_differ": int(((s_ref >= bundle.threshold)
                                          != (s_port >= bundle.threshold)).sum())}
    manifest = {
        "model_version": bundle.model_version, "model_kind": bundle.model_kind,
        "threshold": bundle.threshold, "target_fpr": bundle.target_fpr,
        "features": list(bundle.features), "schema_hash": bundle.schema_hash,
        "sklearn_version": sklearn.__version__, "model_sha256": _sha256(d / MODEL_FILE),
        "portable_sha256": _sha256(d / PORTABLE_FILE),
        "model_size_mb": round((d / MODEL_FILE).stat().st_size / 1024 ** 2, 2),
        "portable_size_mb": round((d / PORTABLE_FILE).stat().st_size / 1024 ** 2, 2),
        "portable_check": check,
        "info": bundle.info,
    }
    (d / MANIFEST_FILE).write_text(json.dumps(to_jsonable(manifest), indent=2), encoding="utf-8")
    return d


def load_bundle(directory: str | Path, portable: bool = True) -> Bundle:
    """Load and verify a bundle (checksums and feature-list hash must match).

    By default the version-independent portable model is used for scoring; the pickle is
    only loaded with ``portable=False`` (requires the training scikit-learn version).
    """
    d = Path(directory)
    manifest = json.loads((d / MANIFEST_FILE).read_text(encoding="utf-8"))
    if feature_hash(manifest["features"]) != manifest["schema_hash"]:
        raise ValueError("manifest feature list does not match schema_hash")
    if portable:
        if _sha256(d / PORTABLE_FILE) != manifest["portable_sha256"]:
            raise ValueError(f"{d / PORTABLE_FILE}: checksum mismatch with manifest")
        model = PortableModel.load(d / PORTABLE_FILE)
    else:
        if _sha256(d / MODEL_FILE) != manifest["model_sha256"]:
            raise ValueError(f"{d / MODEL_FILE}: checksum mismatch with manifest")
        if manifest.get("sklearn_version") != sklearn.__version__:
            warnings.warn(f"bundle trained with scikit-learn {manifest.get('sklearn_version')}, "
                          f"loading with {sklearn.__version__}", stacklevel=2)
        model = joblib.load(d / MODEL_FILE)
    return Bundle(pipeline=model, threshold=float(manifest["threshold"]),
                  features=list(manifest["features"]), model_kind=manifest["model_kind"],
                  model_version=manifest["model_version"],
                  target_fpr=float(manifest["target_fpr"]), info=manifest.get("info", {}))
