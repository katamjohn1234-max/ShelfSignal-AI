import json
import pandas as pd
import numpy as np
from model import HOLD, TUNE, score, rank, fit, calibrate, explain, causes, split
from protocol import COLS
from build import run


def evaluate(r, cols, x, a, evaluator, data):
    tr, tu, ca, va = split(r)
    train, tune, cal, val = [r.loc[m] for m in [tr, tu, ca, va]]
    truth = x.truth[x.truth.store_id.isin(HOLD) & (x.truth.date >= "2026-08-01")]
    truth.to_csv(a / "truth.csv", index=False)
    assert len(truth.date.unique()) == 33 and truth.store_id.nunique() == 3

    def report(name, frame):
        path = a / (name + ".csv")
        frame.to_csv(path, index=False)
        run(
            evaluator,
            "--submission",
            path,
            "--truth",
            a / "truth.csv",
            "--out",
            a / (name + ".json"),
        )
        return json.loads((a / (name + ".json")).read_text())["primary_score"]

    b = pd.read_csv(a / "baseline/R1_predictions_dev.csv")
    scores = {
        "fixed7": report("fixed7", b[b.store_id.isin(HOLD) & (b.date >= "2026-08-01")])
    }
    tuning = {}
    models = {}
    for kind in ["adaptive", "hist", "context_15", "full_15", "full_31", "compact_7"]:
        features = [
            c for c in cols if not (kind.startswith("context") and c.startswith("peer"))
        ]
        if kind == "compact_7":
            features = [
                "surprise",
                "eligible",
                "gap",
                "stock",
                "mu",
                "q",
                "positive_share",
                "after_jump",
                "peer_silent",
                "peer_stale",
                "peer_n",
                "dom",
                "age",
                "cover",
                "since_jump",
                "flat",
                "relative_gap",
            ]
        m = (None if kind == "adaptive" else fit(train, features, kind), features, None)
        models[kind] = m
        tuning[kind] = float(
            rank(tune, score(tune, m)).target.sum() / (20 * len(TUNE) * 16)
        )
        print("July", kind, tuning[kind], flush=True)
    winner = max(tuning, key=tuning.get)
    print("Selected", winner, flush=True)
    # Refit on all ten non-validation stores through July 15 before calibration.
    early = r[~r.store_id.isin(HOLD) & (r.date < "2026-07-16")]
    cause = causes(early, cols)
    for kind, m in models.items():
        if kind == winner:
            continue
        queue = rank(val, score(val, m))
        queue["reason"] = "Validation comparator"
        scores[kind] = report(kind, queue[COLS[:-1]])
    selected = models[winner][1]
    m = (None if winner == "adaptive" else fit(early, selected, winner), selected, None)
    sigmoid = calibrate(cal, m)
    assert sigmoid.coef_[0, 0] > 0
    p = score(val, (m[0], selected, sigmoid))
    q = explain(rank(val, p), cause)
    scores[winner] = report("validation", q[COLS])
    reliability = (
        val.assign(risk=p)
        .groupby(pd.cut(p, np.linspace(0, 1, 11), include_lowest=True), observed=True)
        .agg(
            n=("target", "size"),
            predicted=("risk", "mean"),
            observed=("target", "mean"),
        )
    )
    reliability.index = reliability.index.astype(str)
    reliability.to_csv(a / "reliability.csv")
    pos = truth[truth.label_type != "delisted"]
    starts = (
        pd.read_csv(data / "dev_labels.csv").set_index("episode_id").episode_start_date
    )
    first = q[q.target == 1].groupby("episode_id").date.min()
    latency = (pd.to_datetime(first) - pd.to_datetime(starts.loc[first.index])).dt.days
    confusion = pd.crosstab(
        q.label_type.fillna("normal"), q.predicted_type.replace("", "uncertain")
    )
    confusion.to_csv(a / "confusion.csv")
    v = val.assign(
        flag=val.index.isin(q.index),
        velocity=np.where(val.mu < 0.5, "slow", "regular"),
        store_format=val.store_id.map(x.stores["format"]),
    )
    groups = []
    for c in ["velocity", "store_format", "closed", "age"]:
        for label, g in v.groupby(c):
            neg = g[g.target == 0]
            groups.append(
                dict(
                    group=c,
                    level=str(label),
                    flags=int(g.flag.sum()),
                    false_positive_rate=float(neg.flag.mean()),
                    hits=int((g.target * g.flag).sum()),
                )
            )
    pd.DataFrame(groups).to_csv(a / "groups.csv", index=False)
    metrics = dict(
        tuning=tuning,
        holdout=scores,
        winner=winner,
        validation=HOLD,
        tuning_stores=TUNE,
        early_stores=sorted(early.store_id.unique()),
        candidate_recall=float((val[val.target == 1].stock > 0).mean()),
        brier=float(np.mean((val.target - p) ** 2)),
        mean_days_to_first_in_window_hit=float(latency.mean()),
        missed_episodes=int(pos.episode_id.nunique() - len(first)),
        type_coverage=float((q.predicted_type != "").mean()),
    )
    if winner == "adaptive":
        # No fitted base parameters. Calibrate its causal scores on all public snapshots for deployment.
        selected = ["surprise", "stock"]
        sigmoid = calibrate(r, (None, selected, None))
    return (
        metrics,
        (None if winner == "adaptive" else fit(r, selected, winner), selected, sigmoid),
        causes(r, cols),
    )
