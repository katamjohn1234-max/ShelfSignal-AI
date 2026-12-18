"""Forward-only state, one vector entry per stocked pair."""

import numpy as np
import pandas as pd


def holiday(scope, region):
    return scope == "national" or region.lower() in scope.split("_")


def peer(values, group, eligible):
    n = np.bincount(group, eligible)[group] - eligible
    total = np.bincount(group, values * eligible)[group] - values * eligible
    return total / (n + 3), n


def carry(raw):
    return pd.DataFrame(np.where(raw >= 0, raw, np.nan)).ffill().to_numpy()


def outage(volume, normal, breadth):
    return (volume == 0) | ((volume < 0.08 * normal) & (breadth < 0.05))


def clock(x):
    s = x.stores.index.get_indexer(x.pairs.store_id)
    k = x.products.index.get_indexer(x.pairs.sku_id)
    fmt = x.stores["format"].factorize()[0][s]
    y = x.sales
    raw = x.stock
    stock = carry(raw)
    n = len(s)

    def zeros():
        return np.zeros(n)

    (
        gap,
        open_gap,
        age,
        flat,
        positive,
        since,
        high,
        miss,
        surprise,
        prior_n,
        base,
        q,
        positive_run,
        since_jump,
    ) = [zeros() for _ in range(14)]
    valid = np.zeros_like(y, dtype=bool)
    expected = np.zeros_like(y)
    closed = np.zeros_like(valid)
    volumes = np.array([np.bincount(s, v) for v in y])
    delta = np.diff(stock, axis=0, prepend=stock[:1])
    net = delta + y
    counts = np.bincount(s)
    scopes = x.holidays.groupby("date").scope.agg(list).to_dict()
    for i, d in enumerate(x.dates):
        day = str(d.date())
        sale = y[i] > 0
        good = raw[i] >= 0
        age = np.where(good, 0, age + 1)
        h = stock[i]
        pos = h > 0
        volume = volumes[i]
        normal = volumes[max(0, i - 28) : i].mean(0) if i else volume
        closed[i] = outage(volume, normal, np.bincount(s, sale) / counts)[s]
        valid[i] = good & pos & ~closed[i]
        feed = (np.bincount(s, good) / counts)[s]
        festive = np.array(
            [any(holiday(sc, r) for sc in scopes.get(day, [])) for r in x.stores.region]
        )[s]
        # Refresh from yesterday's history only when a new run can begin.
        refresh = gap == 0
        if i:
            w = slice(max(0, i - 84), i)
            ok = valid[w]
            hits = (ok & (y[w] > 0)).sum(0)
            days = ok.sum(0)
            units = (y[w] * ok).sum(0)
            group = k * 3 + fmt

            def prior(a):
                return (np.bincount(group, a)[group] + 1) / (
                    np.bincount(group, days)[group] + 4
                )

            prior_n = np.where(refresh, days, prior_n)
            base = np.where(refresh, (units + 5 * prior(units)) / (days + 5), base)
            q = np.where(refresh, (hits + 5 * prior(hits)) / (days + 5), q)
            # Estimate context lifts pooled over store, relative to recent volume.
        weekend = d.weekday() >= 5
        prev = np.arange(max(0, i - 84), i)
        same = prev[(i - prev) % 7 == 0]
        lift = (
            np.clip(
                (volumes[same].mean(0) + 1) / (volumes[prev].mean(0) + 1), 0.8, 1.25
            )[s]
            if len(same) >= 5
            else 1
        )
        factor = lift * (1 + 0.15 * x.promo[i] + 0.07 * festive)
        expected[i] = base * factor
        high = np.maximum(high, np.where(sale, gap, 0))
        gap = np.where(sale, 0, gap + 1)
        open_gap = np.where(sale, 0, open_gap + valid[i])
        positive_run = np.where(sale, 0, positive_run + pos)
        positive = np.where(pos, positive + 1, 0)
        since = np.where(pos, 0, since + 1)
        flat = np.where(delta[i] == 0, flat + 1, 1)
        since_jump = np.where(net[i] > 0, 0, since_jump + 1)
        surprise = np.where(
            sale, 0, surprise - valid[i] * np.log1p(-np.clip(q * factor, 0, 0.995))
        )
        miss = np.where(sale, 0, miss + valid[i] * expected[i])
        if day < "2026-06-03" or day >= "2026-09-30":
            continue
        f = dict(
            stock=h,
            raw=raw[i],
            age=age,
            negative=raw[i] < 0,
            feed=feed,
            closed=closed[i],
            flat=flat,
            positive=positive,
            since_positive=since,
            positive_share=positive_run / np.maximum(1, gap),
            gap=gap,
            eligible=open_gap,
            prior_n=prior_n,
            sparse=prior_n < 21,
            mu=base,
            q=q,
            slow=base < 0.5,
            surprise=surprise,
            missed=miss,
            longest=high,
            relative_gap=gap / (high + 1),
            delta=delta[i],
            net=net[i],
            since_jump=since_jump,
            after_jump=(gap > since_jump) & (since_jump > 0),
            cover=h / (base + 0.05),
            weekday=d.weekday(),
            weekend=weekend,
            month=d.month,
            dom=d.day,
            promo=x.promo[i],
            holiday=festive,
        )
        for a in (7, 14, 28, 56, 84):
            w = slice(i + 1 - a, i + 1)
            u = y[w]
            f[f"mean{a}"] = u.mean(0)
            f[f"freq{a}"] = (u > 0).mean(0)
            if a in (7, 28):
                b = stock[w]
                for name, func in [
                    ("min", np.min),
                    ("max", np.max),
                    ("sd", np.std),
                    ("median", np.median),
                ]:
                    f[name + str(a)] = func(b, axis=0)
                f[f"avail{a}"] = valid[w].mean(0)
                f[f"promo{a}"] = x.promo[w].mean(0)
                for sign, label in [(1, "up"), (-1, "down")]:
                    z = net[w] * sign
                    f[label + str(a)] = (z > 0).sum(0)
                    f[label + "Size" + str(a)] = np.maximum(z, 0).sum(0)
        f.update(
            variance=y[w].var(0),
            basket=f["mean84"] / np.maximum(0.01, f["freq84"]),
            drop=base - f["mean7"],
            freq_drop=q - f["freq7"],
            ratio=(f["mean7"] + 0.05) / (f["mean56"] + 0.05),
            change=(base - f["mean7"]) / np.sqrt(y[w].var(0) + 0.05),
            rundown=h / (1 + f["median28"]),
            extreme=np.abs(net[i]) > 3 * x.products.case_pack.to_numpy()[k],
        )
        for name, val in [
            ("selling", f["mean7"] > 0),
            ("silent", gap >= 7),
            ("stale", gap >= 28),
            ("trend", (f["mean7"] + 0.05) / (f["mean84"] + 0.05)),
            ("decline", f["freq28"] < f["freq84"]),
        ]:
            f["peer_" + name], f["peer_n"] = peer(val.astype(float), k, ~closed[i])
        f["peer_format"], _ = peer(
            (y[i] / (0.25 + base)).clip(0, 4) / (1 + 0.15 * x.promo[i]),
            k * 3 + fmt,
            valid[i],
        )
        yield d + pd.Timedelta(days=1), pd.DataFrame(f, dtype="float32")
    x.history = (expected, stock, closed)
