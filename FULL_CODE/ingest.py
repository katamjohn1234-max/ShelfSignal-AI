import numpy as np
import pandas as pd
from types import SimpleNamespace
from protocol import KEY


def load(data, cut=None):
    stores = pd.read_csv(data / "store_master.csv").set_index("store_id")
    products = pd.read_csv(data / "sku_master.csv").set_index("sku_id")
    assert stores.index.is_unique and products.index.is_unique
    holidays = pd.read_csv(data / "holiday_calendar.csv")
    truth = pd.read_csv(data / "dev_truth.csv")
    assert len(stores) == 25 and len(products) == 800
    assert products.case_pack.gt(0).all() and np.allclose(
        products.unit_price_inr - products.unit_cost_inr, products.unit_margin_inr
    )
    assert not stores.isna().any().any() and not products.isna().any().any()
    dev = stores.index[stores.label_split == "dev_labelled"]
    assert len(dev) == 13 and truth.store_id.isin(dev).all()
    assert (
        truth.date.between("2026-06-04", "2026-09-02").all()
        and not truth.duplicated(KEY).any()
    )
    assert truth.label_type.isin(["phantom", "misplaced", "delisted"]).all()
    x = pd.read_parquet(data / "daily_sales_inventory.parquet")
    if cut:
        x = x[x.date <= pd.Timestamp(cut)]
    dates = pd.date_range("2025-04-01", x.date.max())
    shape = len(dates), 14544
    assert (
        len(x) == np.prod(shape)
        and x.units_sold.ge(0).fillna(False).all()
        and x.on_promo.isin([0, 1]).all()
    )
    assert not x[KEY].isna().any().any()
    assert (x.date.to_numpy().reshape(shape) == dates.to_numpy()[:, None]).all(), (
        "Unsorted or incomplete dates"
    )
    pairs = x.iloc[: shape[1]][KEY[1:]].reset_index(drop=True)
    assert not pairs.duplicated().any()
    for k, master in zip(KEY[1:], [stores, products]):
        code = pd.factorize(x[k])[0].reshape(shape)
        assert (code == code[0]).all() and set(pairs[k]) == set(master.index), (
            "Invalid panel or master"
        )
        pairs[k] = pairs[k].astype(str)
    assert len(truth.merge(pairs)) == len(truth)

    def matrix(k):
        return x[k].to_numpy(dtype="float32", na_value=np.nan).reshape(shape)

    return SimpleNamespace(
        dates=dates,
        pairs=pairs,
        stores=stores,
        products=products,
        truth=truth,
        dev=dev,
        holidays=holidays,
        sales=matrix("units_sold"),
        stock=matrix("on_hand_eod"),
        promo=matrix("on_promo"),
    )
