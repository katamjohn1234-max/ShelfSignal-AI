import sqlite3
from contextlib import closing
import pandas as pd

STATUS = ["pending", "in progress", "verified", "resolution requested", "resolved"]
FINDINGS = [
    "Unable to verify",
    "Confirmed missing",
    "Misplaced",
    "Delisted",
    "Item present/false alert",
    "True system OOS",
]


def audits(path, entry=None):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""create table if not exists audits(
        audit_id integer primary key,store_id text,sku_id text,prediction_date text,
        original_rank integer,original_risk real, observed_shelf integer check(observed_shelf>=0),
        observed_backroom integer check(observed_backroom>=0),finding text,action text,status text,notes text,
        operator text,created_at text default current_timestamp,updated_at text default current_timestamp,
        unique(store_id,sku_id,prediction_date))""")
        if entry:
            db.execute("BEGIN IMMEDIATE")
            others = db.execute(
                "select count(*) from audits where store_id=:store_id and prediction_date=:prediction_date and sku_id<>:sku_id",
                entry,
            ).fetchone()[0]
            if others >= 20:
                raise ValueError("The 20-check daily budget has been reached.")
            if not entry["operator"].strip():
                raise ValueError("Enter an operator alias.")
            if entry["status"] in STATUS[2:] and entry["finding"] == FINDINGS[0]:
                raise ValueError(
                    "Choose a verified finding before closing or escalating."
                )
            if any(
                entry.get(k) is not None and entry[k] < 0
                for k in ["observed_shelf", "observed_backroom"]
            ):
                raise ValueError("Counts cannot be negative.")
            db.execute(
                """insert into audits(store_id,sku_id,prediction_date,original_rank,original_risk,observed_shelf,
            observed_backroom,finding,action,status,notes,operator)
            values(:store_id,:sku_id,:prediction_date,:original_rank,:original_risk,:observed_shelf,
            :observed_backroom,:finding,:action,:status,:notes,:operator)
            on conflict(store_id,sku_id,prediction_date) do update set observed_shelf=:observed_shelf,
            observed_backroom=:observed_backroom,finding=:finding,action=:action,status=:status,notes=:notes,
            operator=:operator,updated_at=current_timestamp""",
                entry,
            )
        return pd.read_sql_query(
            "select * from audits order by updated_at desc,audit_id desc", db
        )


def operational(queue, log, day):
    past = log[(log.status == "resolved") & (log.prediction_date <= day)]
    last = pd.to_datetime(
        queue.sku_id.map(past.groupby("sku_id").prediction_date.max())
    )
    age = (pd.Timestamp(day) - last).dt.days
    # Allow new gaps following a sale or a new net stock increase.
    suppress = (age == 0) | (
        (age > 0) & (queue.gap >= age) & (queue.since_jump >= age - 1)
    )
    logged = log.loc[log.prediction_date == day, "sku_id"]
    remaining = max(0, 20 - logged.nunique())
    ordered = queue[~suppress].sort_values(["margin", "rank"], ascending=[False, True])
    active = ordered.sku_id.isin(logged)
    return pd.concat([ordered[active], ordered[~active].head(remaining)]).assign(
        priority=lambda q: range(1, len(q) + 1)
    )


def scenario(queue, days, realization, cost, span):
    q = queue.sort_values(["store_id", "sku_id", "date"]).copy()
    q["morning"] = pd.to_datetime(q.date)
    keys = ["store_id", "sku_id"]
    # An alert stays in the same incident until an intervening sale.
    elapsed = q.groupby(keys).morning.diff().dt.days
    first = q[elapsed.isna() | (q.gap < elapsed)].copy()
    # Stop attribution at a fresh incident if its avoided window overlaps.
    next_gap = (first.groupby(keys).morning.shift(-1) - first.morning).dt.days
    first["days"] = next_gap.fillna(days).clip(upper=days)
    first["units"] = first.confidence * first.mu * first.days * realization
    first["revenue"] = first.units * first.unit_price_inr
    first["gross"] = first.units * first.unit_margin_inr
    gross = first.gross.sum()
    revenue = first.revenue.sum()
    net = gross - cost * len(q)
    return first, dict(
        incidents=len(first),
        attempts=len(q),
        units=first.units.sum(),
        revenue=revenue,
        gross=gross,
        labor=cost * len(q),
        net=net,
        annual_revenue=revenue * 365 / span,
        annual_gross=gross * 365 / span,
        annual_net=net * 365 / span,
    )
