import argparse, os, time, json, hashlib
from pathlib import Path

os.environ["OMP_NUM_THREADS"] = "4"
import numpy as np
import pandas as pd
import psutil, joblib
from build import A, ROOT, PACK, benchmark
from ingest import load
from model import snapshots, score, rank, explain, targets, SEED
from protocol import COLS, KEY, START, END, validate
from evaluation import evaluate
from operations import scenario


def predict(block, model, cause):
    return explain(rank(block, score(block, model), 60), cause)


def save_history(x, a):
    expected, stock, closed = x.history
    x.pairs.to_csv(a / "pairs.csv", index=False)
    x.stores.to_csv(a / "stores.csv")
    x.products.to_csv(a / "products.csv")
    np.savez_compressed(
        a / "history.npz",
        dates=x.dates[-120:].to_numpy(),
        sales=x.sales[-120:],
        stock=stock[-120:],
        raw=x.stock[-120:],
        expected=expected[-120:],
        closed=closed[-120:],
        promo=x.promo[-120:],
    )


def main():
    start = time.perf_counter()
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=PACK / "data")
    parser.add_argument("--artifacts-dir", type=Path, default=A)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "submission")
    parser.add_argument("--evaluator", type=Path)
    parser.add_argument("--cutoff")
    parser.add_argument("--skip-baseline", action="store_true")
    args = parser.parse_args()
    a = args.artifacts_dir
    data = args.data
    evaluator = args.evaluator or data.parent / "evaluate.py"
    a.mkdir(exist_ok=True, parents=True)
    # A previous replay report cannot certify a newly trained model.
    (a / "causality.json").write_text("[]")
    args.out_dir.mkdir(exist_ok=True, parents=True)
    path = args.out_dir / "R1_predictions.csv"
    if not args.skip_baseline:
        benchmark(data.parent, a, data, evaluator)
    x = load(data, args.cutoff)
    if x.dates[-1] < pd.Timestamp("2026-09-02"):
        print(
            "No supported test mornings. Training requires history through September 2."
        )
        pd.DataFrame(columns=COLS).to_csv(path, index=False)
        return
    print("Building causal snapshots", flush=True)
    stream = snapshots(x)
    dev = []
    for block in stream:
        if block.date.iloc[0] >= START:
            break
        dev.append(block)
    cols = [c for c in dev[0] if c not in KEY + ["as_of_date"]]
    r = targets(pd.concat(dev, ignore_index=True), x.truth)
    del dev
    print("Training", r.shape, flush=True)
    metrics, model, cause = evaluate(r, cols, x, a, evaluator, data)
    del r
    joblib.dump((model, cause), a / "models.joblib")
    frames = [predict(block, model, cause)]
    for block in stream:
        frames.append(predict(block, model, cause))
    top = pd.concat(frames, ignore_index=True)
    top.to_parquet(a / "queue.parquet", index=False)
    official = top.loc[top["rank"] <= 20, COLS]
    official.to_csv(path, index=False)
    _, roi = scenario(top[top["rank"] <= 20], 5, 0.8, 15, official.date.nunique())
    (a / "scenario.json").write_text(json.dumps(roi, default=float, indent=2))
    validate(
        path,
        evaluator,
        x.stores.index,
        min(END, str((x.dates[-1] + pd.Timedelta(days=1)).date())),
    )
    save_history(x, a)
    quality = []
    for store in x.stores.index:
        mask = (x.pairs.store_id == store).to_numpy()
        raw = x.stock[:, mask]
        y = x.sales[:, mask]
        quality.append(
            dict(
                store=store,
                missing=int(np.isnan(raw).sum()),
                negative=int((raw < 0).sum()),
                outages=int(np.isnan(raw).all(1).sum()),
                zero_days=int((y.sum(1) == 0).sum()),
                jumps_over_100=int((np.abs(np.diff(raw, axis=0)) > 100).sum()),
            )
        )
    pd.DataFrame(quality).to_csv(a / "quality.csv", index=False)
    mem = psutil.Process().memory_info()
    digest = hashlib.sha256(
        b"".join(f.read_bytes() for f in sorted(ROOT.glob("FULL_CODE/*.py")))
    ).hexdigest()
    metrics.update(
        seed=SEED,
        version="1.0",
        sha256=digest,
        features=model[1],
        train_end="2026-09-02",
        dev_stores=list(x.dev),
        labels=x.truth.label_type.value_counts().to_dict(),
        rows=x.sales.size,
        history_end=str(x.dates[-1].date()),
        seconds=time.perf_counter() - start,
        memory_MB=getattr(mem, "peak_wset", mem.rss) / 1e6,
    )
    (a / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(metrics["holdout"], metrics["seconds"], metrics["memory_MB"])


if __name__ == "__main__":
    main()
