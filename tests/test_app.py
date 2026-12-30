from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_workspace_pages():
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=30).run()
    assert not app.exception
    for page in ["Chart explorer", "AI studio", "Reports", "Overview"]:
        app.radio[0].set_value(page).run()
        assert not app.exception, f"Failed on {page}"


def test_chat_and_report_actions():
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=30).run()
    app.radio[0].set_value("AI studio").run()
    app.chat_input[0].set_value("What is total revenue?").run()
    assert "Revenue totals" in app.session_state["messages"][-1]["content"]
    app.radio[0].set_value("Reports").run()
    assert not app.exception
    assert b"Dataset analysis report" in app.session_state["report_bytes"]
    assert app.get("download_button")
