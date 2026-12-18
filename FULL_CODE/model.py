import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from scipy.special import logit
from lightgbm import LGBMClassifier
from protocol import KEY, START
from clock_features import clock

HOLD = ["STR-06EU", "STR-BFPW", "STR-H5GD"]
TUNE = ["STR-C6U5", "STR-D7PR", "STR-H7AO"]
SEED = 26


def snapshots(x, test_only=False):
    ids = x.pairs
    context = ids.join(x.products, on="sku_id").join(x.stores, on="store_id")
    for c in ["format", "region", "category", "sub_category", "shelf_life_class"]:
        context[c] = context[c].factorize(sort=True)[0]
    static = context[
        [
            "format",
            "region",
            "category",
            "sub_category",
            "shelf_life_class",
            "case_pack",
            "unit_price_inr",
            "unit_cost_inr",
            "unit_margin_inr",
            "size_sqft",
        ]
    ].astype("float32")
    dev = ids.store_id.isin(x.dev)
    for d, f in clock(x):
        day = str(d.date())
        if day < START and test_only:
            continue
        features = pd.concat([f, static], axis=1)
        # Keep IDs and dates outside model input.
        block = pd.concat([ids, features], axis=1)
        block["date"] = day
        block["as_of_date"] = str((d - pd.Timedelta(days=1)).date())
        yield block.loc[dev] if day < START else block


def targets(dev, t):
    r = dev.merge(t, on=KEY, how="left", validate="one_to_one")
    r["target"] = r.label_type.isin(["phantom", "misplaced"]).astype(int)
    return r


def split(r):
    available = ~r.store_id.isin(HOLD)
    train = available & ~r.store_id.isin(TUNE) & (r.date < "2026-07-16")
    tune = r.store_id.isin(TUNE) & r.date.between("2026-07-16", "2026-07-31")
    cal = available & r.date.between("2026-07-16", "2026-07-31")
    val = ~available & (r.date >= "2026-08-01")
    return train, tune, cal, val


def fit(r, cols, kind):
    if kind == "hist":
        clf = HistGradientBoostingClassifier(
            max_iter=60, max_leaf_nodes=15, random_state=SEED, early_stopping=False
        )
    else:
        clf = LGBMClassifier(
            n_estimators=110,
            num_leaves=int(kind.split("_")[-1]),
            learning_rate=0.07,
            min_child_samples=70,
            reg_lambda=2,
            random_state=SEED,
            deterministic=True,
            force_col_wise=True,
            n_jobs=4,
            verbosity=-1,
        )
    return clf.fit(r[cols], r.target)


def score(r, model):
    clf, cols, cal = model
    if clf is None:
        z = r.surprise.to_numpy(dtype=float)
        p = (z + 0.01) / (z + 5)
    else:
        p = clf.predict_proba(r[cols])[:, 1]
    if cal is not None:
        p = cal.predict_proba(transform(p))[:, 1]
    return np.where(r.stock > 0, p, 0.0)


def transform(p):
    return logit(np.clip(np.asarray(p, dtype=float), 1e-9, 1 - 1e-9)).reshape(-1, 1)


def calibrate(r, model):
    raw = score(r, model)
    return LogisticRegression(alpha=0.1).fit(transform(raw), r.target)


def rank(r, p, limit=20):
    out = r.assign(confidence=p).sort_values(
        ["date", "store_id", "confidence", "sku_id"],
        ascending=[True, True, False, True],
    )
    out = out[out.stock > 0].groupby(KEY[:2]).head(limit).copy()
    out["rank"] = out.groupby(KEY[:2]).cumcount() + 1
    return out


def explain(r, cause):
    clf, cols = cause
    z = clf.predict_proba(r[cols])
    r[clf.classes_] = z
    r["predicted_type"] = np.where(z.max(1) >= 0.58, clf.classes_[z.argmax(1)], "")
    r["reason"] = [
        (
            f"{int(v.gap)} days without sales ({int(v.eligible)} eligible), "
            if v.gap
            else "Sold yesterday, "
        )
        + f"{int(v.stock)} units recorded"
        + (f" {int(v.age)}d ago" if v.age else "")
        + f", normal {v.mu:.2f}/day, expected {v.missed:.1f} during gap, "
        + (
            f"{int(round(v.peer_selling * (v.peer_n + 3)))}/{int(v.peer_n)} other stores sold in 7d."
            if v.peer_n
            else "no active peers."
        )
        for v in r.itertuples()
    ]
    return r


def causes(r, cols):
    a = r[r.label_type.notna()]
    clf = LGBMClassifier(
        n_estimators=55,
        num_leaves=10,
        learning_rate=0.08,
        random_state=SEED,
        deterministic=True,
        force_col_wise=True,
        n_jobs=4,
        verbosity=-1,
    )
    return clf.fit(a[cols], a.label_type), cols
