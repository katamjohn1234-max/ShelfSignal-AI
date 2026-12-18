from streamlit.testing.v1 import AppTest
from build import ROOT
from operations import audits


def test_manager_flow(tmp_path, monkeypatch):
    db = tmp_path / "demo.sqlite"
    monkeypatch.setenv("SHELF_DB", str(db))
    ui = AppTest.from_file(str(ROOT / "FULL_CODE/app.py"), default_timeout=40).run()

    def ok():
        assert not ui.exception and not ui.error

    def goto(page):
        ui.radio(key="page").set_value(page).run()
        ok()

    ok()
    assert ui.metric[0].value == "20"
    assert len(ui.dataframe[0].value) == 20
    ui.text_input(key="search").input("missing-sku-id").run()
    assert ui.info
    ui.text_input(key="search").input("").run()
    assert len(ui.get("download_button")) >= 1
    goto("SKU Investigation")
    assert len(ui.get("plotly_chart")) == 1
    ui.text_input(key="operator").input("simulated QA")
    ui.selectbox(key="finding").select("Misplaced")
    ui.selectbox(key="status").select("resolved")
    ui.number_input(key="shelf").set_value(0)
    ui.button(key="save").click().run()
    ok()
    assert len(audits(db)) == 1
    goto("Verification History")
    assert len(ui.dataframe[0].value) == 1
    goto("Morning Audit")
    ui.toggle(key="live").set_value(True).run()
    ok()
    goto("Chain Overview")
    assert len(ui.dataframe[0].value) == 25
    goto("Recovery Simulator")
    old = ui.metric[0].value
    ui.slider(key="realization").set_value(30).run()
    assert ui.metric[0].value != old
    goto("Model & Data Health")
    assert ui.metric
