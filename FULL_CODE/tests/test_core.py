import numpy as np
import pandas as pd
from types import SimpleNamespace
import pytest
from operations import audits, operational, scenario
from clock_features import clock, carry, holiday, peer
from model import split, HOLD, targets
from protocol import validate
from build import A, PACK, ROOT
from verify import check


def fixture():
    dates = pd.date_range(end="2026-06-09", periods=100)
    y = np.full((100, 3), 2, dtype="float32")
    y[:, 2] = 0
    y[-6:, 0] = 0
    y[-4] = 0
    h = np.full_like(y, 7)
    h[-3, 0] = np.nan
    promo = np.zeros_like(y)
    promo[-2, 0] = 1
    return SimpleNamespace(
        dates=dates,
        pairs=pd.DataFrame({"store_id": ["a", "a", "b"], "sku_id": ["x", "y", "x"]}),
        stores=pd.DataFrame(
            {"format": ["A", "B"], "region": ["South", "North"]}, index=["a", "b"]
        ),
        products=pd.DataFrame({"case_pack": [3, 3]}, index=["x", "y"]),
        holidays=pd.DataFrame({"date": ["2026-06-09"], "scope": ["south"]}),
        sales=y,
        stock=h,
        promo=promo,
    )


def test_clock():
    frames = dict(clock(fixture()))
    a = frames[pd.Timestamp("2026-06-10")]
    assert a.gap[0] == 6 and a.eligible[0] == 4
    assert frames[pd.Timestamp("2026-06-07")].closed[0]
    assert frames[pd.Timestamp("2026-06-08")].age[0] == 1
    assert a.mu[0] == frames[pd.Timestamp("2026-06-05")].mu[0]
    assert a.surprise[2] == 0 and a["sparse"][2]
    assert a.holiday.tolist() == [1, 1, 0] and a.promo7[0] > 0 and a.promo7[1] == 0
    assert holiday("north_west", "West") and not holiday("north_west", "East")


def test_peer_and_fill():
    z = carry(np.array([[np.nan, 2], [4, -1], [np.nan, 9]]))
    assert np.isnan(z[0, 0]) and z[1, 1] == 2 and z[2, 0] == 4
    p, n = peer(np.array([1, 0, 1]), np.array([1, 1, 2]), np.array([True, True, True]))
    assert list(p) == [0, 0.25, 0] and list(n) == [1, 1, 0]


def test_slow():
    x = fixture()
    x.sales[:-7, 0] = 0
    x.sales[::12, 0] = 1
    a = list(clock(x))[-1][1]
    assert a.surprise[0] < 1 and a.q[0] < 0.2


def test_split():
    t = pd.read_csv(PACK / "data/dev_truth.csv")
    r = targets(t[["date", "store_id", "sku_id"]], t)
    tr, tu, ca, va = split(r)
    assert not r[tr | ca].store_id.isin(HOLD).any()
    assert r[tr].date.max() < r[tu].date.min() and r[ca].date.max() < r[va].date.min()
    assert not r[r.label_type == "delisted"].target.any()
    assert r.target.sum() == 23156


def test_roi():
    q = pd.DataFrame(
        dict(
            store_id="a",
            sku_id="x",
            date=["2026-09-03", "2026-09-04", "2026-09-07"],
            gap=[4, 5, 1],
            mu=2.4,
            confidence=0.9,
            unit_price_inr=90,
            unit_margin_inr=23.25,
        )
    )
    first, r = scenario(q, 5, 0.8, 10, 5)
    assert first.days.tolist() == [4, 5] and r["attempts"] == 3
    assert first.iloc[-1].revenue == pytest.approx(777.6)
    assert r["annual_net"] == pytest.approx((0.9 * 2.4 * 9 * 0.8 * 23.25 - 30) * 73)


def test_audits(tmp_path):
    p = tmp_path / "audit.sqlite"
    assert audits(p).empty
    entry = dict(
        store_id="a",
        sku_id="x",
        prediction_date="2026-09-03",
        original_rank=1,
        original_risk=0.9,
        observed_shelf=0,
        observed_backroom=None,
        finding="Misplaced",
        action="return",
        status="verified",
        notes="",
        operator="test",
    )
    audits(p, entry)
    audits(p, dict(entry, status="resolved"))
    log = audits(p)
    assert len(log) == 1 and log.status.iloc[0] == "resolved"
    q = pd.DataFrame(dict(sku_id=["x"], gap=[5], since_jump=[9], margin=[1], rank=[1]))
    assert operational(q, log, "2026-09-04").empty
    assert len(operational(q.assign(gap=1), log, "2026-09-06")) == 1
    with pytest.raises(ValueError):
        audits(p, dict(entry, observed_shelf=-1))


def test_submission():
    x = validate(
        ROOT / "submission/R1_predictions.csv",
        PACK / "evaluate.py",
        pd.read_csv(PACK / "data/store_master.csv").store_id,
    )
    assert len(x) == 14000
    q = pd.read_parquet(A / "queue.parquet")
    assert (pd.to_datetime(q.date) - pd.to_datetime(q.as_of_date)).dt.days.eq(1).all()


def test_causality():
    assert all(r["matched"] for r in check())
