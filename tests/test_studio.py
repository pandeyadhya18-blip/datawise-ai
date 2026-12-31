import pandas as pd
import pytest

from datawise.analysis import profile
from datawise.assistant import plan_question
from datawise.insights import insight_brief
from datawise.query import answer_from_plan, answer_question
from datawise.language import simple_answer


@pytest.fixture
def dataset():
    frame = pd.DataFrame({
        "Date": pd.to_datetime(["2025-01-01", "2025-01-31", "2025-02-01", "2025-02-28"] * 3),
        "Category": ["A"] * 4 + ["B"] * 4 + ["C"] * 4,
        "Region": ["North", "South"] * 6,
        "Revenue": [100, 100, 50, 50, 100, 100, 150, 150, 80, 80, 80, 80],
        "Profit": [20, 20, 5, 5, 10, 10, 40, 40, -10, -10, -10, -10],
        "Units": [2, 2, 1, 1] * 3,
    })
    return frame, profile(frame)


@pytest.mark.parametrize("question, expected", [
    ("revenue kitni hai", "1,120"),
    ("sabse zyada profit kis category mein hai", "B has the highest"),
    ("data samjhao", "12 rows"),
    ("कितना revenue है", "1,120"),
])
def test_hinglish_and_hindi(dataset, question, expected):
    frame, info = dataset
    assert expected in answer_question(question, frame, info).text


def test_margin_by_group_and_per_unit(dataset):
    frame, info = dataset
    answer = answer_question("Profit margin by category", frame, info)
    table = answer.table.set_index("Category")
    assert table.loc["B", "Profit / revenue %"] == pytest.approx(20)
    assert table.loc["C", "Profit / revenue %"] == pytest.approx(-12.5)
    assert "per unit is" in answer_question("Revenue per unit", frame, info).text


def test_change_contributions_and_direction(dataset):
    frame, info = dataset
    frame = frame.copy()
    frame.loc[6:7, "Revenue"] = 200
    answer = answer_question("Why did revenue decrease?", frame, info)
    assert "do not show the requested direction" in answer.text
    answer = answer_question("Why did revenue increase?", frame, info)
    assert answer.table is not None
    assert "not proof of causes" in answer.method
    assert answer.table["Change"].sum() == 100


def test_evidence_cards_match_data(dataset):
    frame, info = dataset
    cards = insight_brief(frame, info)
    loss = next(i for i in cards if i.title == "Loss-making Category groups")
    assert "C totals -40" in loss.observation
    margin = next(i for i in cards if i.title == "Margin differences by Category")
    assert "percentage-point" in margin.observation and margin.method
    answer = answer_question("What business decisions should I make?", frame, info)
    assert answer.insights and all(i.method and i.action for i in answer.insights)
    assert answer_question("How can we improve profit?", frame, info).insights


def test_no_unconfirmed_business_claims(dataset):
    frame, _ = dataset
    info = profile(frame, {"Revenue": None, "Profit": None, "Units": None})
    cards = insight_brief(frame, info)
    assert not any("Revenue concentration" in i.title or "Margin differences" in i.title for i in cards)
    assert "not confirmed" in answer_question("What is total revenue?", frame, info).text


def test_year_comparison_respects_scope():
    frame = pd.DataFrame({"Date": pd.to_datetime(["2024-01-01", "2025-01-01", "2024-01-01", "2025-01-01"]),
                          "Region": ["North", "North", "South", "South"], "Revenue": [10, 20, 100, 200]})
    info = profile(frame)
    answer = answer_question("Compare revenue in North 2024 vs 2025", frame, info)
    assert answer.table["Revenue"].tolist() == [10, 20]
    assert "North" in answer.method
    assert "could not identify" in answer_question("Compare revenue in Atlantis 2024 vs 2025", frame, info).text


def test_relationship_and_unsupported_scope(dataset):
    frame, info = dataset
    answer = answer_question("How does revenue affect profit?", frame, info)
    assert answer.table.iloc[0]["Pearson r"] == pytest.approx(frame.Revenue.corr(frame.Profit))
    assert "does not establish" in answer.method
    assert "Filter dataset" in answer_question("Revenue above 100", frame, info).text
    assert "unavailable" in answer_question("Profit by product", frame, info).text


def test_customer_ranking_and_hinglish_response(dataset):
    frame, info = dataset
    frame = frame.assign(**{"Customer ID": ["C1", "C2", "C3"] * 4})
    info = profile(frame)
    answer = answer_question("Top 2 customers by revenue", frame, info)
    assert len(answer.table) == 2
    assert answer.table.columns[0] == "Customer ID"
    assert "ka total" in simple_answer("revenue kitni hai", "Revenue sum is 1,120.")


def test_validated_plans(dataset):
    frame, info = dataset
    answer = answer_from_plan({"intent": "rank", "metric": "Profit", "group": "Category",
                               "direction": "highest", "limit": 2}, frame, info)
    assert answer.table["Category"].tolist() == ["B", "A"]
    assert answer_from_plan({"intent": "sum", "metric": "unknown"}, frame, info).table is None
    assert answer_from_plan({"intent": "rank", "metric": "Profit", "group": "Category",
                             "direction": "highest", "limit": -1}, frame, info).table is None


def test_planner_mock(dataset, monkeypatch):
    from google import genai
    captured = {}

    class Client:
        def __init__(self, **kwargs):
            self.models = self
        def generate_content(self, **kwargs):
            captured.update(kwargs)
            return type("Response", (), {"text": '{"intent":"sum","metric":"Revenue","group":null}'})()
        def close(self):
            captured["closed"] = True

    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    monkeypatch.setattr(genai, "Client", Client)
    plan = plan_question("How much did we earn?", dataset[1])
    assert plan["metric"] == "Revenue" and captured["closed"]
    assert "confirmed_roles" in captured["config"].system_instruction
