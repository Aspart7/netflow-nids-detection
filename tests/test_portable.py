import numpy as np
import pytest

from nids import schema
from nids.data import downcast, normalize_labels, split_xy
from nids.detector import Bundle, load_bundle, save_bundle
from nids.models import build_pipeline
from nids.portable import PortableModel, export_pipeline
from synthetic import make_netflow

FEATS = list(schema.COMMON_FEATURES)


@pytest.mark.parametrize("kind", ["lr", "rf"])
def test_portable_matches_sklearn(kind, tmp_path):
    df = downcast(normalize_labels(make_netflow(n=3_000, n_dup=0, n_inf=30)))
    X, y, _ = split_xy(df, FEATS)
    X = X.to_numpy()
    pipe = build_pipeline(kind, seed=0, **({"n_estimators": 15} if kind == "rf" else {}))
    pipe.fit(X[:2_000], y[:2_000])
    X_new = X[2_000:].copy()
    X_new[:5, 3] = np.nan  # unseen missing values go through the stored medians
    ref = pipe.predict_proba(X_new)[:, 1]
    port = PortableModel(export_pipeline(pipe))
    np.testing.assert_allclose(port.predict_proba(X_new)[:, 1], ref, atol=1e-12)
    np.testing.assert_allclose(port.predict_proba(X_new[0])[:, 1], ref[:1], atol=1e-12)
    if kind == "rf":  # chunked vectorised traversal is exact, whatever the chunk size
        Xi = port._impute(X_new)
        assert np.array_equal(port._rf(Xi, chunk=7), port._rf(Xi))

    b = Bundle(pipeline=pipe, threshold=0.5, features=FEATS, model_kind=kind,
               model_version="t", target_fpr=0.05)
    save_bundle(b, tmp_path / kind, check_X=X_new)
    loaded = load_bundle(tmp_path / kind)  # portable by default, no pickle
    assert isinstance(loaded.pipeline, PortableModel)
    np.testing.assert_allclose(loaded.pipeline.predict_proba(X_new)[:, 1], ref, atol=1e-12)
