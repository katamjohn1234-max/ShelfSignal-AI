import os, json
from pathlib import Path
import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from build import A as DEFAULT, ROOT
from operations import audits, operational, scenario, STATUS, FINDINGS

st.set_page_config(
    page_title="ShelfSignal AI", page_icon=":material/shelves:", layout="wide"
)
st.markdown(
    """<style>
.stApp {background:#f5f8f8;color:#122f39}
[data-testid="stSidebar"] {background:#103643}
[data-testid="stSidebar"] :is(h2,p,label,small) {color:#ecfaf8!important}
[data-testid="stSidebar"] [data-baseweb="select"] * {color:#153440!important}
[data-testid="stMetric"] {background:white;border:1px solid #d8e4e5;border-radius:12px;padding:14px 18px}
[data-testid="stMetricValue"] {color:#006b64;font-size:1.65rem}
.block-container {padding-top:2.5rem;max-width:1650px}
h1,h2,h3 {letter-spacing:-.03em}
</style>""",
    unsafe_allow_html=True,
)
A = Path(os.getenv("SHELF_ARTIFACTS", DEFAULT))
DB = Path(os.getenv("SHELF_DB", A / "checks.sqlite"))
S = st.session_state
pages = [
    "Morning Audit",
    "SKU Investigation",
    "Verification History",
    "Chain Overview",
    "Recovery Simulator",
    "Model & Data Health",
]


def go_to(name, sku=None):
    S.page = name
    if sku:
        S.focus = sku


def money(v):
    digits = str(round(abs(v)))
    front, tail = digits[:-3], digits[-3:]
    while front:
        tail = front[-2:] + "," + tail
        front = front[:-2]
    return ("−" if v < 0 else "") + "₹" + tail


def cards(**items):
    for c, (label, val) in zip(st.columns(len(items)), items.items()):
        c.metric(label.replace("_", " ").replace("80pct", "≥ 80%"), val)


def report(name):
    return json.loads((A / (name + ".json")).read_text())


@st.cache_data
def load(path, version):
    products = pd.read_csv(path / "products.csv").set_index("sku_id")
    stores = pd.read_csv(path / "stores.csv").set_index("store_id")
    q = pd.read_parquet(path / "queue.parquet").join(
        products[["sku_name", "category"]].rename(
            columns={"category": "category_name"}
        ),
        on="sku_id",
    )
    q["cause"] = q.predicted_type.replace("", "uncertain")
    q["margin"] = q.confidence * q.mu * 4 * q.unit_margin_inr
    return q, stores


@st.cache_resource
def histories(path, version):
    with np.load(path / "history.npz") as z:
        return dict(z), pd.read_csv(path / "pairs.csv")


try:
    version = (A / "metrics.json").stat().st_mtime
    allq, stores = load(A, version)
    log = audits(DB)
except (OSError, ImportError, ValueError) as e:
    st.error(
        f"Install FULL_CODE/requirements.txt and run python FULL_CODE/run_pipeline.py first. Check SHELF_ARTIFACTS. {e}"
    )
    st.stop()


def store_name(i):
    r = stores.loc[i]
    return f"{r.city} · {r['format']} · {i}"


with st.sidebar:
    st.header("ShelfSignal AI")
    st.caption("SAFFRON RETAIL   /   RT-01")
    page = st.radio("Workspace", pages, key="page", label_visibility="collapsed")
    st.divider()
    store = st.selectbox("Store", stores.index, format_func=store_name, key="store")
    day = st.selectbox("Audit morning", sorted(allq.date.unique()), key="day")
    live = st.toggle("Operational queue", key="live")
    st.caption(
        "Rank by estimated margin with resolved checks on cooldown."
        if live
        else "Official ranking by calibrated risk. Repeats allowed."
    )
    st.caption("Synthetic data  ·  Local workspace")
asof = pd.Timestamp(day) - pd.Timedelta(days=1)
today = allq[allq.date == day]
history = log[(log.store_id == store) & (log.prediction_date <= day)]
current = history[history.prediction_date == day].set_index("sku_id")
pool = today[today.store_id == store].copy()
pool["status"] = pool.sku_id.map(current.status).astype("string").fillna("pending")
queue = operational(pool, history, day) if live else pool[pool["rank"] <= 20]
st.title(page)
st.caption(
    f"{store_name(store)}   /   {day}   •   Data through {asof:%d %b %Y}   •   Historical replay, data is stale for live use"
)
if pool.closed.any() or pool.feed.min() < 0.8:
    st.warning("Possible store closure or feed outage. Confirm data before acting.")
if queue.age.gt(0).any():
    st.warning(
        "Some stock readings were carried forward. Check stock age in investigation."
    )


def download(df, name):
    st.download_button(
        "Export " + name,
        df.to_csv(index=False).encode("utf-8-sig"),
        name + ".csv",
        "text/csv",
    )


def open_row():
    rows = S.grid.selection.rows
    if rows:
        go_to(pages[1], S.visible[rows[0]])


def drill():
    S.store = S.destination
    go_to(pages[0])


def plot(v):
    data, pairs = histories(A, version)
    idx = pairs.index[(pairs.store_id == store) & (pairs.sku_id == v.sku_id)][0]
    days = st.segmented_control("History in days", [30, 60, 90], default=90) or 90
    t = (
        pd.DataFrame(
            {k: a[:, idx] for k, a in data.items() if k != "dates"},
            index=pd.to_datetime(data["dates"]),
        )
        .loc[:asof]
        .tail(days)
    )
    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.1,
        subplot_titles=["Units sold and expected demand", "Recorded inventory · units"],
    )
    fig.add_trace(
        go.Bar(x=t.index, y=t.sales, name="Sold", marker_color="#087f78"), 1, 1
    )
    fig.add_trace(
        go.Scatter(x=t.index, y=t.expected, name="Expected", line_color="#ce790d"), 1, 1
    )
    fig.add_trace(
        go.Scatter(x=t.index, y=t.stock, name="System stock", line_color="#234965"),
        2,
        1,
    )
    for mask, label, color in [
        (t.raw.isna(), "Carried forward", "#bd492e"),
        (t.closed, "Possible closure", "#9564b9"),
        (t.promo > 0, "Promotion", "#008c9a"),
    ]:
        if mask.any():
            fig.add_trace(
                go.Scatter(
                    x=t.index[mask],
                    y=t.stock[mask],
                    mode="markers",
                    name=label,
                    marker_color=color,
                ),
                2,
                1,
            )
    if v.gap:
        fig.add_vrect(
            x0=max(t.index.min(), asof - pd.Timedelta(days=int(v.gap) - 1)),
            x1=asof,
            fillcolor="#eead39",
            opacity=0.14,
            line_width=0,
        )
    fig.update_layout(
        height=430,
        margin=dict(t=40, l=5, r=10, b=5),
        legend=dict(orientation="h"),
        hovermode="x unified",
    )
    st.plotly_chart(fig, width="stretch")


def form(v):
    old = current.loc[v.sku_id].to_dict() if v.sku_id in current.index else {}

    def count(k):
        return None if pd.isna(old.get(k)) else int(old[k])

    if S.get("editing") != (store, day, v.sku_id):
        S.editing = (store, day, v.sku_id)
        for key in [
            "shelf",
            "back",
            "finding",
            "action",
            "status",
            "notes",
            "operator",
        ]:
            S.pop(key, None)
    with st.form("physical"):
        st.subheader("Physical check")
        st.caption(
            "Leave unknown counts empty. Use a local alias and mark simulated entries in notes."
        )
        a, b = st.columns(2)
        shelf = a.number_input(
            "Shelf units",
            min_value=0,
            value=count("observed_shelf"),
            step=1,
            key="shelf",
        )
        back = b.number_input(
            "Backroom units",
            min_value=0,
            value=count("observed_backroom"),
            step=1,
            key="back",
        )
        finding = st.selectbox(
            "Finding",
            FINDINGS,
            index=FINDINGS.index(old.get("finding", FINDINGS[0])),
            key="finding",
        )
        status = st.selectbox(
            "Status",
            STATUS,
            index=STATUS.index(old.get("status", "pending")),
            key="status",
        )
        action = st.text_input("Action", old.get("action", ""), key="action")
        notes = st.text_area("Notes", old.get("notes", ""), key="notes")
        operator = st.text_input(
            "Operator alias", old.get("operator", ""), key="operator"
        )
        if st.form_submit_button("Save check", key="save", type="primary"):
            try:
                audits(
                    DB,
                    dict(
                        store_id=store,
                        sku_id=v.sku_id,
                        prediction_date=day,
                        original_rank=int(v["rank"]),
                        original_risk=float(v.confidence),
                        observed_shelf=shelf,
                        observed_backroom=back,
                        finding=finding,
                        status=status,
                        action=action,
                        notes=notes,
                        operator=operator,
                    ),
                )
                S.saved = True
                st.rerun()
            except ValueError as e:
                st.error(str(e))
    if S.pop("saved", False):
        st.success("Check saved locally. No inventory changes made.")


if page == pages[0]:
    cards(
        Recommended=len(queue),
        High_risk_80pct=len(queue[queue.confidence >= 0.8]),
        Estimated_margin=money(queue.margin.sum()),
        Checks_logged=f"{len(current)} / 20",
    )
    st.caption(
        "Estimated gross margin for this morning’s picks assumes five avoided days and 80% realization. Repeated picks can overlap."
    )
    a, b, c = st.columns([2, 1, 1])
    term = a.text_input("Find product or SKU", key="search")
    cause = b.selectbox("Suspected cause", ["All"] + sorted(queue.cause.unique()))
    cat = c.selectbox("Category", ["All"] + sorted(queue.category_name.unique()))
    q = queue[
        (queue.sku_name + " " + queue.sku_id).str.contains(
            term, case=False, regex=False
        )
    ]
    if cause != "All":
        q = q[q.cause == cause]
    if cat != "All":
        q = q[q.category_name == cat]
    st.subheader("Shelf checks" if not live else "Margin priority")
    if q.empty:
        st.info("No matching checks. Clear filters or change the store or date.")
    else:
        st.caption("Select a row to investigate. Scroll right for supporting evidence.")
        S.visible = q.sku_id.tolist()
        cols = (["priority"] if live else []) + [
            "rank",
            "sku_name",
            "confidence",
            "cause",
            "stock",
            "gap",
            "mu",
            "margin",
            "status",
            "sku_id",
            "reason",
        ]
        st.dataframe(
            q[cols],
            hide_index=True,
            height=490,
            width="stretch",
            on_select=open_row,
            selection_mode="single-row",
            key="grid",
            column_config=dict(
                priority="Priority",
                rank="Rank",
                sku_name=st.column_config.TextColumn("Product", width=255),
                confidence=st.column_config.ProgressColumn(
                    "Risk", min_value=0, max_value=1, format="percent"
                ),
                cause="Hypothesis",
                stock="On hand",
                gap="Zero days",
                mu=st.column_config.NumberColumn("Units/day", format="%.2f"),
                margin=st.column_config.NumberColumn("Margin", format="₹%.0f"),
                status="Status",
                sku_id="SKU",
                reason=st.column_config.TextColumn("Evidence", width=600),
            ),
        )
    if live:
        download(queue, "operational")
    else:
        path = Path(os.getenv("SHELF_CSV", ROOT / "submission/R1_predictions.csv"))
        if path.exists():
            st.download_button(
                "Download official CSV",
                path.read_bytes(),
                path.name,
                "text/csv",
                help="All stores and supported dates, independent of filters.",
            )
        else:
            st.error("Set SHELF_CSV to the generated R1_predictions.csv path.")
elif page == pages[1]:
    opts = pool[pool.sku_id.isin(set(queue.sku_id) | set(current.index))].set_index(
        "sku_id"
    )
    if opts.empty:
        st.info("No remaining checks for this morning.")
        st.stop()
    if S.get("focus") not in opts.index:
        S.focus = opts.index[0]
    sku = st.selectbox(
        "Product · risk rank",
        opts.index,
        key="focus",
        format_func=lambda i: (
            f"#{opts.loc[i, 'rank']}   {opts.loc[i, 'sku_name']}   /   {i}"
        ),
    )
    v = pool[pool.sku_id == sku].iloc[0]
    left, right = st.columns([2.2, 1], gap="large")
    with left:
        st.subheader("Shelf Twin")
        st.write(v.reason)
        cards(
            Risk=f"{v.confidence:.1%}",
            On_hand=int(v.stock),
            Units_per_day=f"{v.mu:.2f}",
            Zero_days=int(v.gap),
        )
        plot(v)
        st.caption(
            f"Last sale {(asof - pd.Timedelta(days=int(v.gap))):%d %b %Y} · Stock age {int(v.age)}d · {int(v.prior_n)} reliable pre-gap days · Surprise {v.surprise:.2f} · Normal sell-day chance {v.q:.1%}"
        )
        actions = {
            "phantom": "Recount shelf and backroom. Seek approval for reconciliation.",
            "misplaced": "Check adjacent aisles and backroom. Return located units to the correct shelf.",
            "delisted": "Confirm merchandising authorization before acting.",
            "uncertain": "Verify stock manually.",
        }
        st.info(f"Possible {v.cause} · " + actions[v.cause])
        st.caption(
            f"Conditional on a labelled event — phantom {v.phantom:.0%}, misplaced {v.misplaced:.0%}, delisted {v.delisted:.0%}. Ordinary gaps are also possible. Risk uses July sigmoid calibration and can drift."
        )
    with right:
        form(v)
elif page == pages[2]:
    status = st.selectbox("Filter status", ["All"] + STATUS)
    rows = history if status == "All" else history[history.status == status]
    if rows.empty:
        st.info("No checks recorded for this selection through the audit morning.")
    else:
        st.dataframe(rows, hide_index=True)
        chosen = st.selectbox(
            "Edit check",
            rows.audit_id,
            format_func=lambda i: (
                str(rows[rows.audit_id == i].iloc[0].sku_id) + " · " + str(i)
            ),
        )

        def edit():
            row = rows[rows.audit_id == chosen].iloc[0]
            S.day = row.prediction_date
            go_to(pages[1], row.sku_id)

        st.button("Open check", on_click=edit)
        download(rows, "verification-history")
elif page == pages[3]:
    chain = today[today["rank"] <= 20].copy()
    chain["high"] = chain.confidence >= 0.8
    agg = chain.groupby("store_id").agg(
        alerts=("rank", "size"),
        high=("high", "sum"),
        mean_risk=("confidence", "mean"),
        estimated_margin=("margin", "sum"),
        oldest_stock_days=("age", "max"),
    )
    agg["logged_checks"] = (
        log[log.prediction_date == day]
        .groupby("store_id")
        .size()
        .reindex(agg.index, fill_value=0)
    )
    st.caption("Official top 20 per store. Only logged checks represent user entries.")
    st.dataframe(
        stores[["city", "format"]]
        .join(agg)
        .sort_values("estimated_margin", ascending=False)
    )
    st.selectbox(
        "Inspect a store", stores.index, format_func=store_name, key="destination"
    )
    st.button("Open morning audit", on_click=drill)
    st.subheader("Official alerts by category")
    st.bar_chart(chain.category_name.value_counts(), color="#087f78")
elif page == pages[4]:
    st.caption(
        "Hypothetical incremental benefit · official alerts only · price and gross margin from sku_master.csv"
    )
    entire = st.toggle("All 25 stores")
    window = allq[(allq.date <= day) & (allq["rank"] <= 20)]
    if not entire:
        window = window[window.store_id == store]
    span = window.date.nunique()
    st.write(f"{window.date.min()} through {day} · {span} calendar days")
    a, b, c = st.columns(3)
    h = a.slider("Base days avoided", 1, 15, 5)
    rate = b.slider("Realization (%)", 0, 100, 80, key="realization") / 100
    cost = c.number_input("Cost per check (₹)", 0, 1000, 15)
    first, base = scenario(window, h, rate, cost, span)
    cards(
        Annual_revenue=money(base["annual_revenue"]),
        Annual_gross_margin=money(base["annual_gross"]),
        Annual_net=money(base["annual_net"]),
    )
    res = {}
    for label, d, r in [
        ("Conservative", max(1, h // 2), rate * 0.75),
        ("Base", h, rate),
        ("Optimistic", h * 2, min(1, rate * 1.15)),
    ]:
        res[label] = dict(
            days=d, realization=r, **scenario(window, d, r, cost, span)[1]
        )
    st.dataframe(pd.DataFrame(res).T)
    st.caption(
        "A sale between alerts starts a new incident. Credit the first alert once and cap its horizon at the next incident. Every recommended check incurs labor cost."
    )
    st.subheader("Annual net benefit vs days avoided")
    st.line_chart(
        pd.Series(
            {
                d: scenario(window, d, rate, cost, span)[1]["annual_net"]
                for d in range(1, 16)
            },
            name="₹ annual net",
        ),
        color="#087f78",
    )
    v = first.iloc[0]
    st.write(
        f"{v.sku_name} · {v.confidence:.3f} risk × {v.mu:.3f} units/day × {v.days:g} days × {rate:.0%} = {v.units:.2f} expected units. At ₹{v.unit_price_inr:.2f} price and ₹{v.unit_margin_inr:.2f} margin this gives {money(v.revenue)} revenue and {money(v.gross)} gross profit."
    )
    st.caption(
        f"Annual net = (gross profit − {len(window)} checks × ₹{cost}) × 365 / {span}. Short windows, seasonal demand, substitution, repeat incidents and actual repair time can materially change results. No past sales are recovered."
    )
    st.dataframe(
        first[
            [
                "date",
                "store_id",
                "sku_name",
                "confidence",
                "mu",
                "days",
                "units",
                "revenue",
                "gross",
            ]
        ],
        hide_index=True,
    )
else:
    m = report("metrics")
    v = report("validation")
    st.subheader("Public validation · 1 Aug – 2 Sep 2026")
    st.write(
        "Held out " + ", ".join(m["validation"]) + " · Hidden test labels unavailable"
    )
    cards(
        Precision_at_20=f"{v['primary_score']:.2%}",
        Seven_day_rule=f"{report('fixed7')['primary_score']:.2%}",
        Row_recall=f"{v['row_recall']:.2%}",
        Ceiling=f"{v['ceiling_precision_at_20']:.2%}",
    )
    st.write(
        f"Episode recall {v['episode_recall']:.2%} · Decoys {v['share_of_flags_on_delisted_decoys']:.2%} · Brier {m['brier']:.4f} · Version {m['version']} / {m['winner']}"
    )
    st.caption(
        "June 4 – July 15 training on "
        + ", ".join(m["early_stores"])
        + ". Calibration July 16–31. Final deployment refit through September 2 on 13 stores."
    )
    st.bar_chart(pd.Series(m["holdout"], name="Precision@20"), color="#087f78")
    st.subheader("Historical replay checks")
    if (A / "causality.json").exists() and report("causality"):
        st.dataframe(pd.DataFrame(report("causality")), hide_index=True)
    else:
        st.warning("Replay tests pending. Run pytest.")
    for name in ["quality", "reliability", "groups", "confusion"]:
        with st.expander(name.title()):
            st.dataframe(pd.read_csv(A / (name + ".csv")), hide_index=True)
    with st.expander("Evaluator output and model details"):
        st.json(v)
        st.json(m)
