from pathlib import Path
import pandas as pd
import importlib.util

KEY = ["date", "store_id", "sku_id"]
COLS = KEY + ["rank", "confidence", "reason", "predicted_type"]
START = "2026-09-03"
END = "2026-09-30"


def official(path):
    spec = importlib.util.spec_from_file_location("organizer", Path(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def validate(path, evaluator, stores, end=END):
    x, warnings = official(evaluator).load_submission(path)
    expected = pd.MultiIndex.from_product(
        [pd.date_range(START, end).strftime("%Y-%m-%d"), sorted(stores)]
    )
    assert list(x) == COLS and not warnings
    assert x.groupby(KEY[:2]).size().reindex(expected, fill_value=0).eq(20).all()
    assert len(x) == 20 * len(expected)
    assert not x.reason.str.contains(r"[\r\n]").any()
    assert x["rank"].eq(x.groupby(KEY[:2]).cumcount() + 1).all()
    print(f"Validated {len(x)} rows through {end}")
    return x
