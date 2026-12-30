import pandas as pd
import pytest

from datawise.analysis import calculate_sales, load_dataset, profile, quality_notes, verified_findings
from datawise.assistant import local_answer
from datawise.visuals import automatic_visuals


def test_mixed_values_are_not_silently_discarded():
    frame = load_dataset(b"Revenue,Region\n100,North\ninvalid,South\n200,West\n", "data.csv")
    assert frame["Revenue"].tolist() == ["100", "invalid", "200"]
    assert any("mixed numeric" in note for note in quality_notes(frame, profile(frame)))
    assert "Revenue" not in profile(frame).roles


def test_ambiguous_dates_are_not_guessed():
    frame = load_dataset(b"Order Date,Revenue\n01/02/2025,100\n02/03/2025,200\n", "data.csv")
    assert profile(frame).dates == []
    assert any("ambiguous" in note for note in quality_notes(frame, profile(frame)))


def test_month_comparison_requires_coverage_and_adjacent_months():
    frame = load_dataset(b"Date,Revenue\n2025-01-01,100\n2025-01-31,50\n2025-02-01,200\n2025-02-28,100\n", "a.csv")
    findings = verified_findings(frame, profile(frame))
    assert any(f.title == "Monthly comparison" and "+100.0%" in f.summary for f in findings)
    partial = frame.iloc[:-1].copy()
    assert all(f.title != "Monthly comparison" for f in verified_findings(partial, profile(partial)))
    gap = frame.copy()
    gap.loc[gap["Date"].dt.month == 2, "Date"] += pd.Timedelta(60, unit="D")
    assert all(f.title != "Monthly comparison" for f in verified_findings(gap, profile(gap)))


def test_scoped_answers_and_unknown_filters():
    frame = load_dataset(b"Date,Region,Revenue,Profit\n2025-01-01,North,100,20\n2025-02-01,South,200,40\n", "a.csv")
    info = profile(frame)
    assert "100" in local_answer("What is total revenue in North?", frame, info)
    assert "200" in local_answer("What is total revenue in February 2025?", frame, info)
    assert "could not identify" in local_answer("What is total revenue in Atlantis?", frame, info)
    assert "20.00%" in local_answer("What is the profit margin?", frame, info)
    assert "condition" in local_answer("Revenue above 100", frame, info)


def test_visual_selection_and_role_overrides():
    frame = pd.DataFrame({"Temperature": [1, 2, 3, 4, 5, 6], "Pressure": [7, 8, 9, 10, 11, 12]})
    visuals = automatic_visuals(frame, profile(frame))
    assert {v.kind for v in visuals} == {"Distribution", "Relationship"}
    mapped = profile(frame, {"Revenue": "Temperature", "Profit": "Temperature"})
    assert any("multiple roles" in note for note in quality_notes(frame, mapped))
    assert "Map both" in local_answer("What is profit margin?", frame, mapped)


def test_calculated_sales_conventions():
    frame = pd.DataFrame({"Price": [100, 50, 20], "Qty": [2, 3, 1], "Discount": [10, 20, None]})
    assert calculate_sales(frame, "Price", "Qty", "Discount", "percent").iloc[:2].tolist() == [180, 120]
    assert calculate_sales(frame, "Price", "Qty").tolist() == [200, 150, 20]
    with pytest.raises(ValueError):
        calculate_sales(frame, "Price", "Qty", "Discount", "fraction")
    with pytest.raises(ValueError):
        calculate_sales(frame, "Price", "Price")
