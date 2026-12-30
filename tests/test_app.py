from pathlib import Path

from streamlit.testing.v1 import AppTest
from datawise.sample import sample_dataset


def test_workspace_pages():
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=30).run()
    assert not app.exception
    for page in ["Data profile", "Business intelligence", "Chart explorer", "AI studio", "Reports", "Overview"]:
        app.radio[0].set_value(page).run()
        assert not app.exception, f"Failed on {page}"


def test_chat_and_report_actions():
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=30).run()
    app.radio[0].set_value("AI studio").run()
    app.chat_input[0].set_value("What is total revenue?").run()
    assert "Revenue sum is" in app.session_state["messages"][-1]["content"]
    app.radio[0].set_value("Reports").run()
    assert not app.exception
    assert b"Dataset analysis report" in app.session_state["report_bytes"]
    assert app.get("download_button")


def test_filters_and_metric_settings():
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=30).run()
    next(box for box in app.selectbox if box.label == "Group field").set_value("Region").run()
    next(box for box in app.multiselect if box.label == "Keep groups").set_value(["North"]).run()
    assert not app.exception
    assert app.session_state["frame"].shape[0] == 1200
    app.radio[0].set_value("Reports").run()
    assert not app.exception
    count = int((sample_dataset()["Region"] == "North").sum())
    assert f"Rows<br><strong>{count:,}</strong>".encode() in app.session_state["report_bytes"]


def test_explorer_controls():
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=30).run()
    app.radio[0].set_value("Chart explorer").run()
    for kind in ["Bar", "Line", "Area", "Pie", "Donut", "Histogram", "Scatter", "Box", "Heatmap", "Correlation matrix"]:
        next(box for box in app.selectbox if box.label == "Chart type").set_value(kind).run()
        assert not app.exception, kind
        assert app.get("plotly_chart"), kind
