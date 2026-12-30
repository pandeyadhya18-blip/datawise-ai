import io

import pandas as pd
import pytest

from datawise.analysis import (
    aggregate_context, business_insights, excel_sheets, load_dataset, profile, trend_chart,
)
from datawise.assistant import generate_ai, local_answer
from datawise.report import build_report
from datawise.sample import sample_dataset


def test_csv_profile_and_answers():
    frame = load_dataset(
        b"Order Date,Region,Revenue,Profit\n2024-01-01,North,100,20\n"
        b"2024-02-01,South,200,30\n2024-02-01,South,200,30\n2024-03-01,North,,10\n",
        "sales.csv",
    )
    info = profile(frame)
    assert (info.rows, info.columns, info.missing, info.duplicates) == (4, 4, 1, 1)
    assert info.roles == {"Revenue": "Revenue", "Profit": "Profit"}
    assert info.dates == ["Order Date"]
    assert "500" in local_answer("What is total revenue?", frame, info)
    assert "1" in local_answer("How many duplicates?", frame, info)
    assert len(trend_chart(frame, "Order Date", "Revenue").data) == 1
    assert business_insights(frame, info)
    assert aggregate_context(frame, info)["numeric_summary"]["Revenue"]["sum"] == 500


def test_excel_sheet_selection():
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        pd.DataFrame({"Revenue": [10]}).to_excel(writer, sheet_name="First", index=False)
        pd.DataFrame({"Profit": [25]}).to_excel(writer, sheet_name="Second", index=False)
    content = buffer.getvalue()
    assert excel_sheets(content) == ["First", "Second"]
    assert load_dataset(content, "book.xlsx", "Second")["Profit"].iloc[0] == 25


def test_empty_and_unrecognized_files():
    with pytest.raises(ValueError):
        load_dataset(b"", "empty.csv")
    with pytest.raises(ValueError):
        load_dataset(b"a\n1", "data.txt")


def test_report_and_sample():
    frame = sample_dataset()
    info = profile(frame)
    assert info.rows == 1200
    assert info.duplicates == 0
    report = build_report(frame, info, "<sample>", "Review <data>")
    assert "&lt;sample&gt;" in report
    assert "Review &lt;data&gt;" in report
    assert "plotly" in report.lower()
    assert "Column profile" in report
    answer = local_answer("Show top categories by profit", frame, info)
    assert "by Category" in answer
    assert "average" in local_answer("What is average revenue?", frame, info)


def test_non_business_data_and_identifiers():
    frame = load_dataset(b"Customer ID,Postal Code,Group\n001,01234,A\n002,05678,B\n", "data.csv")
    info = profile(frame)
    assert info.numeric == []
    assert frame["Customer ID"].iloc[0] == "001"
    assert info.roles == {}
    assert "2 rows" in local_answer("How many rows?", frame, info)


def test_gemini_integration_with_mock(monkeypatch):
    from google import genai

    captured = {}

    class FakeClient:
        def __init__(self, **kwargs):
            self.models = self

        def generate_content(self, **kwargs):
            captured.update(kwargs)
            return type("Response", (), {"text": "Calculated response"})()

        def close(self):
            captured["closed"] = True

    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    monkeypatch.setattr(genai, "Client", FakeClient)
    frame = sample_dataset()
    assert generate_ai("What is revenue?", frame, profile(frame)) == "Calculated response"
    assert captured["closed"]
    assert captured["contents"] == "What is revenue?"
    assert "numeric_summary" in captured["config"].system_instruction
