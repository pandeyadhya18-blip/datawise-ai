"""A small, deterministic question planner. No user or model code is executed."""

from dataclasses import dataclass
from dataclasses import replace
from calendar import month_name
import re

import pandas as pd

from .analysis import Profile, calculated_recommendations, format_number, normalized_name, verified_findings
from .metrics import anomaly_notes, dimension_field, quality_score
from .insights import Insight, insight_brief
from .language import normalize_question


@dataclass
class Answer:
    text: str
    method: str = ""
    table: pd.DataFrame | None = None
    chart: str | None = None
    focus: dict | None = None
    insights: list[Insight] | None = None


def _metric(text: str, info: Profile) -> str | None:
    aliases = {"Revenue": ("revenue", "sales"), "Profit": ("profit",), "Units": ("units", "quantity")}
    for role, words in aliases.items():
        if any(_mentions(text, word) for word in words):
            return info.roles.get(role)
    return next((c for c in sorted(info.numeric, key=len, reverse=True) if _mentions(text, c)), None)


def _unknown_scope(clause: str, frame: pd.DataFrame, info: Profile) -> bool:
    """Reject unrecognized scope words even when a valid date is also present."""
    rest = clause
    labels = [str(v) for col in info.categories for v in frame[col].dropna().unique()]
    labels += list(map(str, frame.columns)) + [month_name[i].lower() for i in range(1, 13)]
    for label in sorted(labels, key=len, reverse=True):
        name = normalized_name(label)
        if name:
            rest = re.sub(r"(?<!\w)" + re.escape(name) + r"(?!\w)", " ", rest)
    rest = re.sub(r"\b(?:19|20)\d{2}\b", " ", rest)
    allowed = {"and", "vs", "versus", "to", "with", "compared", "compare", "in", "for", "by",
               "the", "of", "within", "where", "each", "every", "year", "years"}
    return any(word not in allowed for word in rest.split())


def _compare_years(text: str, frame: pd.DataFrame, info: Profile, years: list[str]) -> Answer:
    if len(set(years)) != 2 or not info.dates:
        return Answer("Select a primary date field and specify two distinct years.")
    measure = _metric(text, info)
    if not measure:
        return Answer("Name a confirmed metric to compare across the two years.")
    roles = [role for role, words in {"Revenue": ("revenue", "sales"), "Profit": ("profit",),
                                      "Units": ("units", "quantity")}.items()
             if any(_mentions(text, word) for word in words)]
    if len(roles) > 1:
        return Answer("Compare one metric at a time for a year comparison.")
    clause = re.search(r"\b(?:in|for|where|within)\s+(.+)", text)
    scope = []
    if clause:
        if _unknown_scope(clause[1], frame, info):
            return Answer("I could not identify that filter. Select it in Filter dataset and ask again.")
        for col in info.categories:
            values = [v for v in frame[col].dropna().unique() if _mentions(clause[1], str(v))]
            if values:
                frame = frame[frame[col].isin(values)]
                scope.append(f"{col}: {', '.join(map(str, values))}")
        if not scope and not any(y in clause[1] for y in years):
            return Answer("I could not identify that filter. Select it in Filter dataset and ask again.")
    date = info.dates[0]
    years = sorted(set(years))
    pairs = frame[[date, measure]].dropna()
    pairs = pairs[pairs[date].dt.year.isin([int(y) for y in years])]
    grouped = pairs.groupby(pairs[date].dt.year)[measure].agg(["sum", "count"])
    if any(int(y) not in grouped.index for y in years):
        return Answer("Both years need observed values for this comparison.")
    old, new = (float(grouped.loc[int(y), "sum"]) for y in years)
    delta = new - old
    pct = f" ({delta / old * 100:+.1f}%)" if old > 0 else ""
    table = grouped.loc[[int(y) for y in years]].rename(columns={"sum": measure, "count": "Observed rows"})
    table.index.name = "Year"
    group = _group_name(text, frame)
    if group and group != measure:
        grouped_pairs = frame[[date, group, measure]].dropna()
        grouped_pairs = grouped_pairs[grouped_pairs[date].dt.year.isin([int(y) for y in years])]
        pivot = grouped_pairs.groupby([group, grouped_pairs[date].dt.year], observed=True)[measure].sum(min_count=1).unstack()
        if all(int(y) in pivot.columns for y in years):
            pivot = pivot[[int(y) for y in years]]
            pivot["Change"] = pivot[int(years[1])] - pivot[int(years[0])]
            pivot.columns = [str(c) for c in pivot.columns]
            return Answer(f"Observed {measure} by {group} for {years[0]} and {years[1]}.",
                          "Sum of observed values. Missing group-years remain blank; coverage may differ.",
                          pivot.reset_index().head(50), focus={"measure": measure, "group": group})
    note = "Sum of non-missing values in each year. Coverage may differ between years."
    if scope:
        note += " Scope · " + "; ".join(scope) + "."
    return Answer(f"Observed {measure} changed by {format_number(delta)}{pct} from {years[0]} to {years[1]}.",
                  note,
                  table.reset_index(), "line", {"measure": measure, "group": None})


def answer_from_plan(plan: dict, frame: pd.DataFrame, info: Profile) -> Answer:
    """Execute a small set of validated operations on the current view."""
    intent = plan.get("intent")
    metric, group = plan.get("metric"), plan.get("group")
    if intent == "insights":
        return Answer("Review opportunities calculated from the current view.",
                      "Actions are suggestions for investigation.", insights=insight_brief(frame, info)[:6])
    if intent == "summary":
        return answer_question("Explain the dataset", frame, info)
    if intent == "margin":
        if group is not None and group not in info.categories:
            return Answer("The requested grouping is unavailable.")
        return answer_question("Profit margin" + (f" by {group}" if group in info.categories else ""), frame, info)
    if intent not in ("sum", "mean", "median", "min", "max", "rank", "trend") or metric not in info.numeric:
        return Answer("I could not map that question to a supported calculation. Name a metric and a comparison.")
    if group is not None and group not in info.categories:
        return Answer("The requested grouping is unavailable. Select a grouping field in Chart explorer.")
    if intent == "trend":
        if not info.dates:
            return Answer("Select a primary date field for a trend.")
        date = info.dates[0]
        pairs = frame[[date, metric]].dropna()
        if pairs.empty:
            return Answer("No paired dates and values are available.")
        table = pairs.groupby(pairs[date].dt.to_period("M"))[metric].sum(min_count=1).reset_index()
        table[date] = table[date].astype(str)
        return Answer(f"Monthly observed sums of {metric}.", "Calendar completeness is unverified.",
                      table, "line", {"measure": metric, "group": None})
    operation = "sum" if intent == "rank" else intent
    if intent == "rank" and not group:
        return Answer("Name a grouping field to rank.")
    if group:
        pairs = frame[[group, metric]].dropna()
        if pairs.empty:
            return Answer("No paired group labels and values are available.")
        table = pairs.groupby(group, observed=True)[metric].agg(operation).reset_index()
        if intent == "rank":
            direction, limit = plan.get("direction"), plan.get("limit", 5)
            if direction not in ("highest", "lowest") or type(limit) is not int or not 1 <= limit <= 20:
                return Answer("Choose a valid ranking direction and limit.")
            table = table.sort_values(metric, ascending=direction == "lowest").head(limit)
        else:
            table = table.head(50)
        return Answer(f"Observed {operation} of {metric} by {group}.",
                      "Missing pairs are excluded. Ranking uses the observed group sums.",
                      table, "bar", {"measure": metric, "group": group})
    values = frame[metric].dropna()
    if values.empty:
        return Answer("This field has no observed numeric values.")
    return Answer(f"{metric} {operation} is {format_number(float(values.agg(operation)))}.",
                  f"{operation.title()} of {len(values):,} non-missing values.",
                  focus={"measure": metric, "group": None})


def _explain_month_change(text: str, frame: pd.DataFrame, info: Profile) -> Answer:
    measure = _metric(text, info)
    if not measure or not info.dates:
        return Answer("Confirm the metric and primary date field to examine changes.")
    date = info.dates[0]
    pairs = frame[[date, measure]].dropna()
    if pairs.empty:
        return Answer("No paired dates and metric values are available.")
    months = pairs.groupby(pairs[date].dt.to_period("M"))[measure].sum(min_count=1).sort_index()
    if len(months) < 2:
        return Answer("At least two observed months are needed to examine a change.")
    previous, latest = months.index[-2:]
    if (latest.ordinal != previous.ordinal + 1 or pairs[date].min().normalize() > previous.start_time
            or pairs[date].max().normalize() < latest.end_time.normalize()):
        return Answer("The latest adjacent calendar months are not fully covered by the date span. Select a comparable period in Filter dataset.",
                      "A date span cannot establish source completeness even when calendar boundaries are covered.")
    old, new = float(months.iloc[-2]), float(months.iloc[-1])
    delta = new - old
    pct = f" ({delta / old * 100:+.1f}%)" if old > 0 else ""
    text_result = f"Observed {measure} changed by {format_number(delta)}{pct} from {previous} to {latest}."
    if (any(_mentions(text, w) for w in ("decreased", "decrease", "dropped", "fell", "fall", "decline")) and delta >= 0
            or any(_mentions(text, w) for w in ("increased", "increase", "grew")) and delta <= 0):
        return Answer(text_result + " The latest comparable months do not show the requested direction.",
                      "Observed monthly sums. Specify a different period if needed. Source completeness is unverified.")
    group = _group_name(text, frame)
    if not group:
        group = next((c for kind in ("Category", "Product", "Region")
                      if (c := dimension_field(frame, kind)) and c != measure), None)
    table = None
    if group and group != measure:
        subset = frame[[date, group, measure]].dropna()
        subset = subset[subset[date].dt.to_period("M").isin([previous, latest])]
        if not subset.empty:
            pivot = subset.groupby([group, subset[date].dt.to_period("M")], observed=True)[measure].sum().unstack()
            if previous in pivot and latest in pivot:
                pivot = pivot[[previous, latest]].dropna()
                if not pivot.empty:
                    pivot["Change"] = pivot[latest] - pivot[previous]
                    pivot = pivot.loc[pivot["Change"].abs().sort_values(ascending=False).index].head(20)
                    pivot.columns = [str(c) for c in pivot.columns]
                    table = pivot.reset_index()
                    text_result += f" The largest paired-group change is {table.iloc[0][group]} at {format_number(float(table.iloc[0]['Change']))}."
    return Answer(text_result, "Monthly sums use observed values. Group changes include only groups observed in both months. "
                  "These are contributions to change, not proof of causes. Source completeness is unverified.",
                  table, focus={"measure": measure, "group": group})


def _mentions(text: str, value: str) -> bool:
    name = normalized_name(value)
    return bool(name and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text))


def _group_name(text: str, frame: pd.DataFrame) -> str | None:
    candidates = list(dict.fromkeys(
        [c for kind in ("Product", "Region", "Category", "Customer") if (c := dimension_field(frame, kind))]
        + [c for c in frame.columns if frame[c].dtype == object and 1 < frame[c].nunique() <= 50]
    ))
    for col in sorted(candidates, key=len, reverse=True):
        name = normalized_name(col)
        plural = name[:-1] + "ies" if name.endswith("y") else name + "s"
        if _mentions(text, name) or _mentions(text, plural):
            return col
    for kind, aliases in {"Category": ("category", "categories", "segment", "segments"),
                          "Product": ("product", "products", "item", "items"),
                          "Region": ("region", "regions", "country", "countries", "city", "cities"),
                          "Customer": ("customer", "customers", "client", "clients")}.items():
        if any(_mentions(text, word) for word in aliases):
            field = dimension_field(frame, kind)
            if field:
                return field
    return None


def answer_question(question: str, frame: pd.DataFrame, info: Profile, previous: dict | None = None) -> Answer:
    if re.search(r"[<>]|\b(?:above|below|excluding|except|greater than|less than|not in)\b", question.lower()):
        return Answer("Use Filter dataset to select that scope, then ask again.")
    question = normalize_question(question)
    text = normalized_name(question)
    previous = previous or {}
    years = re.findall(r"\b(?:19|20)\d{2}\b", text)
    if len(set(years)) > 1 and any(_mentions(text, w) for w in ("compare", "versus", "vs", "change", "changed")):
        return _compare_years(text, frame, info, years)
    followup = bool(re.match(r"^(and|also|what about|now|by|how about)\b", text))
    scope = dict(previous.get("scope", {})) if followup else {}
    scope["groups"] = dict(scope.get("groups", {}))
    months = [i for i in range(1, 13) if _mentions(text, month_name[i].lower())]
    clause = re.search(r"\b(?:in|for|within|where)\s+(.+)", text)
    matched = False
    if clause:
        if (years or months) and _unknown_scope(clause[1], frame, info):
            return Answer("I could not identify that filter. Select it in Filter dataset and ask again.")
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
        _mentions(clause[1], phrase) for phrase in ("simple language", "this dataset", "the dataset", "the data",
                                                   "business", "each", "every", "profit", "revenue", "sales")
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
    relationship = any(_mentions(text, w) for w in ("correlation", "correlate", "relationship", "affect", "impact", "effect"))
    if relationship:
        fields = [c for c in info.numeric if _mentions(text, c)]
        for role, words in {"Revenue": ("sales", "revenue"), "Profit": ("profit",), "Units": ("units", "quantity")}.items():
            col = info.roles.get(role)
            if col and col not in fields and any(_mentions(text, w) for w in words):
                fields.append(col)
        if len(fields) != 2:
            return Answer("Name exactly two numeric fields to examine their association. The data cannot establish causation.")
        pairs = frame[fields].dropna()
        if len(pairs) < 5 or any(pairs[c].nunique() < 2 for c in fields):
            return Answer("At least five paired observations with variation in both fields are required.")
        r = pairs[fields[0]].corr(pairs[fields[1]])
        table = pd.DataFrame([{"Field 1": fields[0], "Field 2": fields[1], "Paired rows": len(pairs), "Pearson r": r}])
        return Answer(f"Observed Pearson correlation between {fields[0]} and {fields[1]} is {r:.2f}.",
                      "Pairwise complete rows. Association does not establish cause or direction.", table)
    if re.search(r"\bbetween\b", question.lower()):
        return Answer("Use Filter dataset to select that scope, then ask again.")
    if any(_mentions(text, word) for word in ("last month", "this month", "last year", "this year")):
        return Answer("Select the intended date range in Filter dataset or specify a year.")
    if (_mentions(text, "why") or _mentions(text, "growth")) and any(_mentions(text, word) for word in
                                        ("decreased", "decrease", "increased", "increase", "dropped", "fell", "fall", "decline", "change", "changed", "grew")):
        return _explain_month_change(text, frame, info)
    if _mentions(text, "growth"):
        return _explain_month_change(text, frame, info)
    if any(_mentions(text, word) for word in ("forecast", "predict", "why")):
        return Answer("I cannot establish causes or forecasts from observed totals. Select a date range for a comparison.")
    if any(_mentions(text, word) for word in ("insights", "insight", "recommendations", "recommend", "how is the business doing",
                                               "what can we improve", "how to improve", "improve profit", "improve profitability",
                                               "increase profit", "increase revenue", "grow revenue", "grow sales",
                                               "what should we do", "what should i do", "suggest actions", "action plan",
                                               "strategies", "strategy", "decisions", "business problems",
                                               "risks", "risk", "issues", "opportunities", "opportunity")):
        insights = insight_brief(frame, info)
        if not insights:
            return Answer("No business review signals are available. Confirm business metrics or inspect Data profile.",
                          "Insights require confirmed metrics, supported group fields or data quality flags.")
        return Answer("Here are the strongest review opportunities in the current data.",
                      "Each observation is calculated from the current view. Actions are suggestions for investigation.",
                      insights=insights[:6])
    if any(_mentions(text, word) for word in ("how many rows", "row count", "how many records", "dataset size")):
        return Answer(f"The current view contains {info.rows:,} rows and {info.columns:,} columns.",
                      "Counts include all rows in the current view.")
    if any(_mentions(text, word) for word in ("list columns", "what columns", "which columns")):
        return Answer("Columns: " + ", ".join(map(str, frame.columns)) + ".")
    if _mentions(text, "how many customers"):
        customer = dimension_field(frame, "Customer")
        if not customer:
            return Answer("No recognized customer field is available.")
        return Answer(f"There are {frame[customer].nunique(dropna=True):,} distinct observed customers.",
                      f"Count of unique non-missing {customer} values.")
    if _mentions(text, "per unit") or _mentions(text, "per units"):
        numerator = _metric(text, info)
        units = info.roles.get("Units")
        if not numerator or not units or numerator == units:
            return Answer("Confirm a revenue or profit field and a distinct units field.")
        pairs = frame[[numerator, units]].dropna()
        total = float(pairs[units].sum())
        if total <= 0:
            return Answer("A positive paired units total is required.")
        return Answer(f"{numerator} per unit is {format_number(float(pairs[numerator].sum()) / total)}.",
                      f"Ratio of sums over {len(pairs):,} rows with both values.")
    if _mentions(text, "per"):
        return Answer("Specify the numerator and denominator or use Chart explorer for a custom calculation.")
    if any(_mentions(text, w) for w in ("anomaly", "anomalies", "unusual", "outliers")):
        notes = anomaly_notes(frame, info)
        return Answer(" ".join(notes) if notes else "No values were flagged by the available IQR checks.",
                      "Values outside 1.5×IQR fences are candidates for review, not confirmed errors.")
    if any(_mentions(text, w) for w in ("missing", "duplicates", "quality")):
        score = quality_score(info)
        return Answer(f"The view has {info.missing:,} missing cells and {info.duplicates:,} repeated rows.",
                      f"Completeness {score.completeness:.1f}%. Uniqueness {score.uniqueness:.1f}%.")
    if any(_mentions(text, w) for w in ("explain the dataset", "explain dataset", "summarize dataset", "summary", "describe dataset")):
        return Answer(f"This view contains {info.rows:,} rows and {info.columns:,} columns. "
                      + " ".join(f.summary for f in verified_findings(frame, info)),
                      "Counts and confirmed metric sums use the current filtered view.",
                      insights=insight_brief(frame, info)[:3])
    if any(_mentions(text, w) for w in ("profit margin", "profit margins", "profit to revenue ratio")):
        revenue, profit = info.roles.get("Revenue"), info.roles.get("Profit")
        if not revenue or not profit or revenue == profit:
            return Answer("Confirm distinct revenue and profit fields in Analysis settings.")
        group = _group_name(text, frame)
        if group and group not in (revenue, profit):
            pairs = frame[[group, revenue, profit]].dropna()
            grouped = pairs.groupby(group, observed=True)[[revenue, profit]].sum(min_count=1)
            grouped = grouped[grouped[revenue] > 0].copy()
            if grouped.empty:
                return Answer("No groups have a positive paired revenue total.")
            grouped["Profit / revenue %"] = grouped[profit] / grouped[revenue] * 100
            grouped = grouped.sort_values("Profit / revenue %", ascending=False)
            leader = grouped.index[0]
            return Answer(f"{leader} has the highest observed profit-to-revenue ratio at {grouped.iloc[0]['Profit / revenue %']:.2f}%.",
                          f"Ratio of paired sums by {group}. Groups with nonpositive revenue are excluded.",
                          grouped.head(20).reset_index(), focus={"measure": profit, "group": group})
        if any(_mentions(text, w) for w in ("by category", "by product", "by region", "by group")):
            return Answer("The requested grouping field is unavailable. Select a field in Chart explorer.")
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
    if not group and any(_mentions(text, w) for w in ("by category", "by product", "by region", "which category",
                                                      "which product", "which region", "by group")):
        return Answer("The requested grouping field is unavailable. Select a field in Chart explorer.")
    if not group and any(_mentions(text, w) for w in ("best product", "top product", "top products", "top categories",
                                                      "best category", "top regions", "best region", "top customers")):
        return Answer("The requested grouping field is unavailable. Select a field in Chart explorer.")
    ranking = any(_mentions(text, w) for w in ("best", "highest", "top", "bottom", "lowest", "worst", "perform", "performs", "performance"))
    trend = any(_mentions(text, w) for w in ("trend", "over time", "monthly"))
    default_measure = not measure and (ranking or trend)
    if default_measure:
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
        requested = re.search(r"\b(?:top|bottom)\s+(\d+)\b", text)
        limit = max(1, min(20, int(requested[1]))) if requested else 20
        if _mentions(text, "bottom"):
            table = table.sort_values(measure)
        top = table.head(limit)
        leader = top.iloc[0]
        ascending = ascending or _mentions(text, "bottom")
        summary = (f"{leader[group]} has the {'lowest' if ascending else 'highest'} observed {operation} of {measure} "
                   f"at {format_number(float(leader[measure]))}." if ranking else
                   f"Observed {operation} of {measure} by {group}.")
        method = f"{operation.title()} by {group}; {len(table):,} groups. Showing up to {limit}. Missing pairs excluded."
        if default_measure:
            method += f" No metric was specified, so the ranking uses confirmed {measure}."
        return Answer(summary, method,
                      top, "bar", {"measure": measure, "group": group})
    values = frame[measure].dropna()
    if values.empty:
        return Answer("This field has no observed numeric values.")
    value = values.agg(operation)
    return Answer(f"{measure} {operation} is {format_number(float(value))}.",
                  f"{operation.title()} of {len(values):,} non-missing values. Repeated rows are included.",
                  focus={"measure": measure, "group": None})
