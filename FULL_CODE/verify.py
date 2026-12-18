"""Regenerate the complete supported test prefix from truncated inputs."""

import json
import joblib
import pandas as pd
from build import A, PACK, ROOT
from ingest import load
from model import snapshots
from protocol import COLS
from run_pipeline import predict


def replay(cut, perturb=False):
    model, cause = joblib.load(A / "models.joblib")
    assert cut >= "2026-09-02"
    x = load(PACK / "data", None if perturb else cut)
    if perturb:
        future = x.dates > cut
        x.sales[future] = 999
        x.stock[future] = 0
        x.promo[future] = 1 - x.promo[future]
    end = str((pd.Timestamp(cut) + pd.Timedelta(days=1)).date())
    reference = pd.read_csv(
        ROOT / "submission/R1_predictions.csv", keep_default_na=False
    )
    ref = reference[reference.date <= end]
    frames = []
    for block in snapshots(x, test_only=True):
        if block.date.iloc[0] > end:
            break
        q = predict(block, model, cause)
        frames.append(q.loc[q["rank"] <= 20, COLS])
    actual = pd.concat(frames, ignore_index=True)
    assert actual.date.max() == end
    pd.testing.assert_frame_equal(ref, actual, check_dtype=False, rtol=0, atol=1e-12)
    return dict(cutoff=cut, perturbed=perturb, rows=len(actual), last=end, matched=True)


def check():
    result = [replay("2026-09-07"), replay("2026-09-23"), replay("2026-09-09", True)]
    (A / "causality.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    print(check())
