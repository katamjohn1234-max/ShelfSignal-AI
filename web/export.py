"""Regenerate the immutable web snapshot after the offline pipeline."""
import json
import shutil
from pathlib import Path
import pandas as pd
import numpy as np

root = Path(__file__).resolve().parent
a = root.parents[1] / "artifacts"
out = root / "public" / "snapshot"
out.mkdir(exist_ok=True, parents=True)
q = pd.read_parquet(a / "queue.parquet")
cols = "date store_id sku_id rank confidence reason predicted_type stock mu gap since_jump unit_price_inr unit_margin_inr age feed closed phantom misplaced delisted prior_n surprise q".split()
official = q[q["rank"] <= 20]
csv = root.parent / "submission/R1_predictions.csv"
ref = pd.read_csv(csv)
pd.testing.assert_frame_equal(official[ref.columns].reset_index(drop=True).fillna(""), ref.fillna(""), check_dtype=False)
shutil.copyfile(csv, out / csv.name)
summary = {name: json.loads((a / f"{name}.json").read_text()) for name in ["metrics","validation","fixed7","causality","scenario"]}
for name in ["quality","groups","confusion","reliability","products","stores"]:
    summary[name] = json.loads(pd.read_csv(a / f"{name}.csv").to_json(orient="records"))
summary["dates"] = sorted(q.date.unique().tolist())
(out / "index.json").write_text(json.dumps(summary, allow_nan=False, separators=(",",":")))
official["date store_id sku_id age gap confidence mu unit_price_inr unit_margin_inr".split()].to_json(out / "chain.json",orient="records",double_precision=15)
pairs = pd.read_csv(a / "pairs.csv")
with np.load(a / "history.npz") as z:
    arrays = dict(z)
dates = pd.to_datetime(arrays.pop("dates")).strftime("%Y-%m-%d").tolist()
for store, group in q.groupby("store_id"):
    group[cols].to_json(out / f"{store}.json",orient="records",double_precision=15)
    indices = pairs[(pairs.store_id == store) & pairs.sku_id.isin(group.sku_id)]
    history = {"dates": dates, "fields": list(arrays)}
    for i, sku in indices.sku_id.items():
        history[sku] = json.loads(pd.DataFrame({k:v[:,i] for k,v in arrays.items()}).to_json(orient="values",double_precision=5))
    assert set(group.sku_id) <= history.keys()
    (out / f"{store}-history.json").write_text(json.dumps(history,separators=(",",":")))
print(len(q), "candidates,", len(ref), "official predictions verified")
