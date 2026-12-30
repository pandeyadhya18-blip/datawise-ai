import io

import pandas as pd
import pytest

from datawise.analysis import load_dataset, profile
from datawise.charts import ChartQuery, build_chart
from datawise.exports import analysis_tables, build_pdf
from datawise.metrics import (anomaly_notes, business_views, correlation_matrix,
                              descriptive_statistics, outlier_summary, quality_score)
from datawise.query import answer_question
from datawise.assistant import explain_calculation
from datawise.report import build_report


@pytest.fixture
def data():
    frame = pd.DataFrame({
        "Date": pd.date_range("2025-01-01", periods=12),
        "Category": ["A", "B"] * 6,
        "Region": ["North", "South", "East"] * 4,
        "Product": ["P", "Q", "R"] * 4,
        "Customer ID": ["C1", "C2", "C3", "C4"] * 3,
        "Revenue": list(range(10, 22)),
        "Profit": [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, -20],
    })
    return frame, profile(frame)


@pytest.mark.parametrize("kind", ["Bar", "Line", "Area", "Pie", "Donut", "Histogram", "Scatter", "Box", "Heatmap", "Correlation matrix"])
def test_all_chart_types(data, kind):
    frame, info = data
    if kind == "Histogram":
        query = ChartQuery(kind, "Revenue", group="Category")
    elif kind == "Scatter":
        query = ChartQuery(kind, "Revenue", "Profit", "Category")
    elif kind == "Box":
        query = ChartQuery(kind, "Category", "Revenue")
    elif kind == "Correlation matrix":
        query = ChartQuery(kind, fields=("Revenue", "Profit"))
    else:
        query = ChartQuery(kind, "Category", "Revenue", "Region" if kind == "Heatmap" else None)
    result = build_chart(frame, info, query)
    assert len(result.figure.data) > 0
    assert result.note
    if kind in ("Bar", "Line", "Area", "Pie", "Donut"):
        assert result.table["Value"].sum() == frame["Revenue"].sum()


def test_quality_and_business_math(data):
    frame, info = data
    score = quality_score(info)
    assert score.score == 100
    stats = descriptive_statistics(frame, info).set_index("Field")
    assert stats.loc["Revenue", "Mean"] == frame["Revenue"].mean()
    assert correlation_matrix(frame, info).loc["Revenue", "Profit"] == pytest.approx(frame["Revenue"].corr(frame["Profit"]))
    assert not outlier_summary(frame, info).empty
    assert any("negative Profit" in n for n in anomaly_notes(frame, info))
    views = {v.title: v for v in business_views(frame, info)}
    assert views["Category performance"].table["Revenue"].sum() == frame["Revenue"].sum()
    assert views["Customer spend bands"].table["Customers"].sum() == 4


def test_query_followup_and_unconfirmed_roles(data):
    frame, info = data
    first = answer_question("Which category has the highest revenue?", frame, info)
    assert first.focus["group"] == "Category"
    second = answer_question("And profit?", frame, info, first.focus)
    assert second.focus["measure"] == "Profit" and second.focus["group"] == "Category"
    assert second.table["Profit"].sum() == frame["Profit"].sum()
    unconfirmed = profile(frame, {"Revenue": None, "Profit": None, "Units": None})
    assert "not confirmed" in answer_question("What is total revenue?", frame, unconfirmed).text
    assert "58" in answer_question("What is total revenue in North?", frame, info).text
    assert "Profit / revenue" in answer_question("What is profit margin?", frame, info).text


def test_multiple_metric_aggregations(data):
    frame, info = data
    answer = answer_question("What is the average revenue and profit?", frame, info)
    assert answer.table.set_index("Field").loc["Revenue", "Mean"] == pytest.approx(frame.Revenue.mean())
    grouped = answer_question("Average revenue and profit by category", frame, info)
    expected = frame.groupby("Category")["Profit"].mean()
    assert grouped.table.set_index("Category")["Profit"].to_dict() == expected.to_dict()
    trend = answer_question("Monthly revenue and profit trend", frame, info)
    assert trend.table["Revenue"].sum() == frame.Revenue.sum()


def test_exports_and_invalid_charts(data):
    frame, info = data
    tables = analysis_tables(frame, info)
    assert tables["Business KPIs"].set_index("Role").loc["Revenue", "Total"] == frame["Revenue"].sum()
    assert build_pdf(frame, info, "Example").startswith(b"%PDF")
    html = build_report(frame, info, "Example")
    assert "Methodology" in html and "Quality indicator" in html
    with pytest.raises(ValueError):
        build_chart(frame.assign(Profit=-1), info, ChartQuery("Pie", "Category", "Profit"))
    with pytest.raises(ValueError):
        build_chart(frame, info, ChartQuery("Heatmap", "Category", "Revenue"))
    with pytest.raises(ValueError):
        build_chart(frame, info, ChartQuery("Donut", "Category", "Revenue", aggregation="Mean"))


def test_pdf_handles_missing_monthly_measure(data):
    frame, info = data
    frame = frame.copy()
    frame["Revenue"] = float("nan")
    assert build_pdf(frame, info, "Missing revenue").startswith(b"%PDF")


def test_import_variants_and_missing_score():
    frame = load_dataset(b"Region,Revenue\nNA,10\nWest,\nWest,20\nWest,20\n", "data.csv")
    info = profile(frame)
    assert frame["Region"].iloc[0] == "NA"
    assert (info.missing, info.duplicates) == (1, 1)
    assert quality_score(info).score == pytest.approx(60 * (7 / 8) + 40 * (3 / 4))
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False, sheet_name="Data")
    assert len(load_dataset(buffer.getvalue(), "data.xlsx", "Data")) == 4


def test_interpretation_and_provider_failure(monkeypatch):
    from google import genai

    class Client:
        text = "Review the observed differences before acting."
        def __init__(self, **kwargs):
            self.models = self
        def generate_content(self, **kwargs):
            return type("Response", (), {"text": self.text})()
        def close(self):
            pass

    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    monkeypatch.setattr(genai, "Client", Client)
    assert "Review" in explain_calculation("question", "Revenue is 10", "Sum")
    Client.text = "Revenue increased 30%."
    with pytest.raises(ValueError):
        explain_calculation("question", "Revenue is 10", "Sum")
    monkeypatch.delenv("GEMINI_API_KEY")
    monkeypatch.setattr("datawise.assistant.setting", lambda name: None)
    with pytest.raises(ValueError):
        explain_calculation("question", "result", "method")
