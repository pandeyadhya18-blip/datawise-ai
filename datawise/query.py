"""A small, deterministic question planner. No user or model code is executed."""

from dataclasses import dataclass
from dataclasses import replace
from calendar import month_name
import re

import pandas as pd

from .analysis import Profile, calculated_recommendations, format_number, normalized_name, verified_findings
from .metrics import anomaly_notes, dimension_field, quality_score


@dataclass
class Answer:
    text: str
    method: str = ""
    table: pd.DataFrame | None = None
    chart: str | None = None
    focus: dict | None = None


def _mentions(text: str, value: str) -> bool:
    name = normalized_name(value)
    return bool(name and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text))


def _group_name(text: str, frame: pd.DataFrame) -> str | None:
    candidates = list(dict.fromkeys(
        [c for kind in ("Product", "Region", "Category") if (c := dimension_field(frame, kind))]
        + [c for c in frame.columns if frame[c].dtype == object and 1 < frame[c].nunique() <= 50]
    ))
    for col in sorted(candidates, key=len, reverse=True):
        name = normalized_name(col)
        plural = name[:-1] + "ies" if name.endswith("y") else name + "s"
        if _mentions(text, name) or _mentions(text, plural):
            return col
    if _mentions(text, "categories"):
        return dimension_field(frame, "Category")
    return None


def answer_question(question: str, frame: pd.DataFrame, info: Profile, previous: dict | None = None) -> Answer:
    text = normalized_name(question)
    previous = previous or {}
    followup = bool(re.match(r"^(and|also|what about|now|by|how about)\b", text))
    scope = dict(previous.get("scope", {})) if followup else {}
    scope["groups"] = dict(scope.get("groups", {}))
    years = re.findall(r"\b(?:19|20)\d{2}\b", text)
    months = [i for i in range(1, 13) if _mentions(text, month_name[i].lower())]
    clause = re.search(r"\b(?:in|for|within|where)\s+(.+)", text)
    matched = False
    if clause:
        for col in info.categories:
            values = [v for v in frame[col].dropna().unique() if _mentions(clause[1], str(v))]
            if values:
                scope["groups"][col] = values
                matched = True
    if years:
        if len(set(years)) != 1 or not info.dates:
            return Answer("Select a date range in Filter dataset.")
        scope["year"] = int(years[0])
        scope.pop("month", None)
    if months:
        if len(months) != 1 or "year" not in scope or not info.dates:
            return Answer("Specify a month and year or use Filter dataset.")
        scope["month"] = months[0]
    if clause and not matched and not years and not months and not any(
        _mentions(clause[1], phrase) for phrase in ("simple language", "this dataset", "the dataset", "the data")
    ):
        return Answer("I could not identify that filter. Select it in Filter dataset and ask again.")
    scoped = frame
    for col, values in scope["groups"].items():
        scoped = scoped[scoped[col].isin(values)]
    if "year" in scope:
        scoped = scoped[scoped[info.dates[0]].dt.year == scope["year"]]
    if "month" in scope:
        scoped = scoped[scoped[info.dates[0]].dt.month == scope["month"]]
    if scoped.empty:
        return Answer("No rows match the requested scope.")
    scoped_info = replace(info, rows=len(scoped), missing=int(scoped.isna().sum().sum()),
                          duplicates=int(scoped.duplicated().sum())) if len(scoped) != len(frame) else info
    result = _answer_scoped(question, scoped, scoped_info, previous)
    labels = [f"{col}: {', '.join(map(str, values))}" for col, values in scope["groups"].items()]
    if "year" in scope:
        labels.append(str(scope["year"]) + (f"-{scope['month']:02d}" if "month" in scope else ""))
    if labels and result.method:
        result.method += " Scope · " + "; ".join(labels) + "."
    if result.focus:
        result.focus["scope"] = scope
    return result


def _answer_scoped(question: str, frame: pd.DataFrame, info: Profile, previous: dict) -> Answer:
    text = normalized_name(question)
    if re.search(r"[<>]|\b(?:above|below|between|excluding|except|greater than|less than)\b", question.lower()):
        return Answer("Use Filter dataset to select that scope, then ask again.")
    if any(_mentions(text, word) for word in ("forecast", "predict", "why", "last month", "this month", "last year", "this year")):
        return Answer("I cannot establish causes or forecasts from observed totals. Select a date range for a comparison.")
    if any(_mentions(text, w) for w in ("anomaly", "anomalies", "unusual", "outliers")):
        notes = anomaly_notes(frame, info)
        return Answer(" ".join(notes) if notes else "No values were flagged by the available IQR checks.",
                      "Values outside 1.5×IQR fences are candidates for review, not confirmed errors.")
    if any(_mentions(text, w) for w in ("business problems", "risks", "risk", "issues")):
        notes = anomaly_notes(frame, info)
        score = quality_score(info)
        notes.append(f"Completeness is {score.completeness:.1f}% and {info.duplicates:,} repeated rows remain.")
        return Answer(" ".join(notes), "Quality counts and IQR flags describe observed data. They do not establish business causes.")
    if any(_mentions(text, w) for w in ("strategies", "strategy", "decisions", "recommendations", "recommend")):
        return Answer(" ".join(calculated_recommendations(frame, info)),
                      "Suggestions use confirmed metric totals, paired profit-to-revenue ratios and quality counts.")
    if any(_mentions(text, w) for w in ("missing", "duplicates", "quality")):
        score = quality_score(info)
        return Answer(f"The view has {info.missing:,} missing cells and {info.duplicates:,} repeated rows.",
                      f"Completeness {score.completeness:.1f}%. Uniqueness {score.uniqueness:.1f}%.")
    if any(_mentions(text, w) for w in ("explain the dataset", "summarize dataset", "summary", "describe dataset")):
        return Answer(f"This view contains {info.rows:,} rows and {info.columns:,} columns. "
                      + " ".join(f.summary for f in verified_findings(frame, info)),
                      "Counts and confirmed metric sums use the current filtered view.")
    if _mentions(text, "profit margin") or _mentions(text, "profit to revenue ratio"):
        revenue, profit = info.roles.get("Revenue"), info.roles.get("Profit")
        if not revenue or not profit or revenue == profit:
            return Answer("Confirm distinct revenue and profit fields in Analysis settings.")
        pairs = frame[[revenue, profit]].dropna()
        total = float(pairs[revenue].sum())
        if total <= 0:
            return Answer("A positive paired revenue total is required for the ratio.")
        return Answer(f"Profit / revenue is {float(pairs[profit].sum()) / total * 100:.2f}%.",
                      f"Ratio of sums over {len(pairs):,} rows with both values.")

    role_words = {"Revenue": ("revenue", "sales"), "Profit": ("profit",), "Units": ("units", "quantity")}
    requested_roles = [role for role, words in role_words.items() if any(_mentions(text, w) for w in words)]
    operation = next((op for words, op in [(("average", "mean"), "mean"), (("median",), "median"),
                                          (("minimum",), "min"), (("maximum",), "max")]
                      if any(_mentions(text, word) for word in words)), "sum")
    if len(requested_roles) > 1:
        if any(role not in info.roles for role in requested_roles):
            return Answer("Confirm each requested metric in Analysis settings.")
        measures = list(dict.fromkeys(info.roles[role] for role in requested_roles))
        if len(measures) != len(requested_roles):
            return Answer("Map distinct fields to the requested business metrics.")
        if any(_mentions(text, w) for w in ("trend", "over time", "monthly")):
            if not info.dates:
                return Answer("Select a primary date field in Analysis settings to show a trend.")
            date = info.dates[0]
            pairs = frame.dropna(subset=[date])
            if pairs.empty:
                return Answer("No observed dates are available.")
            grouped = pairs.groupby(pairs[date].dt.to_period("M"))[measures]
            table = (grouped.sum(min_count=1) if operation == "sum" else grouped.agg(operation)).reset_index()
            table[date] = table[date].astype(str)
            return Answer(f"Monthly {operation} for the requested metrics.",
                          "Observed months only. Missing values are excluded for each metric.", table,
                          focus={"measure": measures[0], "group": None})
        group = _group_name(text, frame)
        if group:
            grouped = frame.groupby(group, observed=True)[measures]
            table = (grouped.sum(min_count=1) if operation == "sum" else grouped.agg(operation)).reset_index()
            return Answer(f"Observed {operation} by {group}.", "Missing values are excluded and repeated rows are included.",
                          table.head(50), focus={"measure": measures[0], "group": group})
        values = [frame[c].sum(min_count=1) if operation == "sum" else frame[c].agg(operation) for c in measures]
        table = pd.DataFrame({"Field": measures, operation.title(): values})
        return Answer(f"Observed {operation} for the requested metrics.", "Missing values are excluded and repeated rows are included.",
                      table, focus={"measure": measures[0], "group": None})
    measure = None
    if requested_roles:
        role = requested_roles[0]
        measure = info.roles.get(role)
        if not measure:
            return Answer(f"{role} is not confirmed. Select its field in Analysis settings first.")
    else:
        measure = next((c for c in sorted(info.numeric, key=len, reverse=True) if _mentions(text, c)), None)
    followup = bool(re.match(r"^(and|also|what about|now|by|how about)\b", text))
    if not measure and followup:
        measure = previous.get("measure")
    group = _group_name(text, frame)
    if followup and not group:
        group = previous.get("group")
    ranking = any(_mentions(text, w) for w in ("best", "highest", "top", "lowest", "worst", "perform"))
    trend = any(_mentions(text, w) for w in ("trend", "over time", "monthly"))
    if not measure and (ranking or trend):
        measure = info.roles.get("Revenue") or info.roles.get("Profit")
    if not measure or measure not in info.numeric:
        return Answer("Name a confirmed metric or numeric field. Try a total, a comparison by a field, or an observed trend.")
    if trend:
        if not info.dates:
            return Answer("Select a primary date field in Analysis settings to show a trend.")
        date = info.dates[0]
        pairs = frame[[date, measure]].dropna()
        if pairs.empty:
            return Answer("No paired dates and values are available.")
        table = pairs.groupby(pairs[date].dt.to_period("M"))[measure].agg(operation).reset_index()
        table[date] = table[date].astype(str)
        return Answer(f"Monthly {operation} of {measure} across observed months.",
                      "Months with no observed values are omitted. Calendar completeness is unverified.",
                      table, "line", {"measure": measure, "group": None})
    if group:
        pairs = frame[[group, measure]].dropna()
        if pairs.empty:
            return Answer("No paired group labels and values are available.")
        table = pairs.groupby(group, observed=True)[measure].agg(operation).reset_index()
        ascending = any(_mentions(text, w) for w in ("lowest", "worst"))
        table = table.sort_values(measure, ascending=ascending)
        top = table.head(20)
        leader = top.iloc[0]
        return Answer(f"{leader[group]} has the {'lowest' if ascending else 'highest'} observed {operation} of {measure} "
                      f"at {format_number(float(leader[measure]))}.",
                      f"{operation.title()} by {group}; {len(table):,} groups. Showing up to 20. Missing pairs excluded.",
                      top, "bar", {"measure": measure, "group": group})
    values = frame[measure].dropna()
    if values.empty:
        return Answer("This field has no observed numeric values.")
    value = values.agg(operation)
    return Answer(f"{measure} {operation} is {format_number(float(value))}.",
                  f"{operation.title()} of {len(values):,} non-missing values. Repeated rows are included.",
                  focus={"measure": measure, "group": None})
