from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import PurePath

import numpy as np
import pandas as pd
import plotly.graph_objects as go

COLORS = ["#087F8C", "#6366D9", "#E79A42", "#28A88A", "#9871D4", "#D56788"]
ROLE_NAMES = {
    "Revenue": ("revenue", "total revenue", "net revenue", "sales", "sales amount", "total sales", "net sales", "turnover"),
    "Profit": ("profit", "net profit", "gross profit", "total profit", "earnings", "margin amount"),
    "Units": ("units", "quantity", "qty", "units sold", "quantity sold"),
}


def normalized_name(value: str) -> str:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(value))
    return " ".join(re.findall(r"[\w]+", spaced.lower().replace("_", " ")))


def excel_sheets(content: bytes) -> list[str]:
    with pd.ExcelFile(io.BytesIO(content)) as workbook:
        return workbook.sheet_names


def load_dataset(content: bytes, filename: str, sheet: str | int = 0) -> pd.DataFrame:
    notes = []
    extension = PurePath(filename).suffix.lower()
    if not content:
        raise ValueError("The file is empty.")
    if extension == ".csv":
        def read_csv(encoding: str) -> pd.DataFrame:
            header = pd.read_csv(io.BytesIO(content), encoding=encoding, nrows=0)
            identifiers = {c: "string" for c in header.columns
                           if re.search(r"\b(id|code|zip|postal|phone)\b", normalized_name(c))}
            return pd.read_csv(io.BytesIO(content), encoding=encoding, dtype=identifiers,
                               keep_default_na=False, na_values=[""])

        try:
            frame = read_csv("utf-8-sig")
        except UnicodeDecodeError:
            frame = read_csv("cp1252")
    elif extension in {".xlsx", ".xls"}:
        frame = pd.read_excel(io.BytesIO(content), sheet_name=sheet, keep_default_na=False, na_values=[""])
    else:
        raise ValueError("Please choose a CSV, XLSX or XLS file.")
    if frame.empty or not len(frame.columns):
        raise ValueError("The selected file or sheet has no data rows.")
    names, used = [], set()
    for raw in frame.columns:
        base = str(raw).strip() or "Column"
        name, suffix = base, 2
        while name in used:
            name, suffix = f"{base} ({suffix})", suffix + 1
        names.append(name)
        used.add(name)
    frame.columns = names
    frame = frame.replace(r"^\s*$", np.nan, regex=True)
    notes.append("Blank cells are treated as missing. Text markers such as NA are retained.")
    for col in frame.select_dtypes(include="object").columns:
        name = normalized_name(col)
        values = frame[col]
        if re.search(r"\b(date|datetime|timestamp|time|day)\b", name):
            parsed = pd.to_datetime(values, errors="coerce", format="mixed", utc=True)
            # Slash dates can mean different things in different locales.
            ambiguous = values.dropna().astype(str).str.match(r"^\s*(0?[1-9]|1[0-2])[/.-](0?[1-9]|1[0-2])[/.-]\d{2,4}\s*$").any()
            if not ambiguous and parsed.notna().sum() == values.notna().sum() and parsed.notna().any():
                frame[col] = parsed.dt.tz_convert(None)
                notes.append(f"Parsed {col} as dates using UTC where time zones were present.")
                continue
            if values.notna().any():
                notes.append(f"{col} looks like a date field but was kept as text because its format is ambiguous or contains invalid dates.")
        if re.search(r"\b(id|code|zip|postal|phone)\b", name):
            continue
        if values.dropna().astype(str).str.match(r"^0\d+").any():
            continue
        cleaned = values.astype("string").str.replace(r"[$£€₹]", "", regex=True).str.strip()
        cleaned = cleaned.str.replace(r"(?<=\d),(?=\d{3}(?:\D|$))", "", regex=True)
        numeric = pd.to_numeric(cleaned, errors="coerce")
        if numeric.notna().sum() == values.notna().sum() and numeric.notna().any():
            frame[col] = numeric.astype(float)
            notes.append(f"Parsed numeric text in {col}. Currency symbols were removed and grouped commas were treated as thousands separators.")
        elif numeric.notna().any() and (numeric.notna().sum() >= max(1, values.notna().sum() * 0.8)
                                       or any(name in aliases for aliases in ROLE_NAMES.values())):
            notes.append(f"{col} contains mixed numeric and text values and was kept as text.")
    for col in frame.select_dtypes(include="number").columns:
        invalid = frame[col].isin([np.inf, -np.inf]).sum()
        if invalid:
            notes.append(f"Converted {int(invalid)} infinite values in {col} to missing values.")
        frame[col] = frame[col].replace([np.inf, -np.inf], np.nan)
    frame.attrs["import_notes"] = notes
    return frame


@dataclass
class Profile:
    rows: int
    columns: int
    missing: int
    duplicates: int
    numeric: list[str]
    dates: list[str]
    categories: list[str]
    roles: dict[str, str]


def profile(frame: pd.DataFrame, role_overrides: dict[str, str | None] | None = None) -> Profile:
    numeric = [c for c in frame.select_dtypes(include="number").columns
               if not re.search(r"\b(id|code|zip|postal|phone)\b", normalized_name(c))]
    dates = list(frame.select_dtypes(include=["datetime", "datetimetz"]).columns)
    categories = [c for c in frame.columns if c not in numeric + dates
                  and not re.search(r"\b(id|code|zip|postal|phone)\b", normalized_name(c))
                  and not re.search(r"\b(date|datetime|timestamp|time|day)\b", normalized_name(c))
                  and 1 < frame[c].nunique(dropna=True) <= 50]
    roles = {}
    for role, aliases in ROLE_NAMES.items():
        for alias in aliases:
            match = next((c for c in numeric if normalized_name(c) == alias), None)
            if match is not None:
                roles[role] = match
                break
    if role_overrides:
        for role, col in role_overrides.items():
            if col is None:
                roles.pop(role, None)
            elif col in numeric:
                roles[role] = col
    return Profile(len(frame), len(frame.columns), int(frame.isna().sum().sum()),
                   int(frame.duplicated().sum()), numeric, dates, categories, roles)


def format_number(value: float) -> str:
    if not np.isfinite(value):
        return "—"
    if float(value).is_integer():
        return f"{value:,.0f}"
    if 0 < abs(value) < 0.000001:
        return f"{value:.6g}"
    return f"{value:,.6f}".rstrip("0").rstrip(".")


def calculate_sales(frame: pd.DataFrame, price: str, quantity: str, discount: str | None = None,
                    discount_mode: str = "none") -> pd.Series:
    """Calculate row sales using an explicitly selected discount convention."""
    if price == quantity or discount in (price, quantity):
        raise ValueError("Choose different fields for price, quantity and discount.")
    result = frame[price].astype(float) * frame[quantity].astype(float)
    if not np.isfinite(result.dropna()).all():
        raise ValueError("The calculated sales values exceed the supported numeric range.")
    if discount_mode == "none":
        return result
    if not discount:
        raise ValueError("Choose a discount field.")
    values = frame[discount]
    if discount_mode in ("fraction", "percent"):
        limit = 1 if discount_mode == "fraction" else 100
        if ((values.dropna() < 0) | (values.dropna() > limit)).any():
            raise ValueError(f"Discount values must be between 0 and {limit}.")
        return result * (1 - values / limit)
    if discount_mode == "amount":
        return result - values
    raise ValueError("Unknown discount convention.")


def preferred_category(frame: pd.DataFrame, info: Profile) -> str | None:
    priority = ("category", "segment", "region", "department", "channel", "product", "country", "city")
    def rank(col):
        name = normalized_name(col)
        order = next((i for i, word in enumerate(priority) if word in name.split()), len(priority))
        return order, abs(int(frame[col].nunique()) - 8)
    return min(info.categories, key=rank) if info.categories else None


@dataclass
class Finding:
    title: str
    summary: str
    evidence: str


def quality_notes(frame: pd.DataFrame, info: Profile) -> list[str]:
    notes = list(frame.attrs.get("import_notes", []))
    if info.missing:
        notes.append(f"{info.missing:,} missing cells. Calculations exclude missing values where required.")
    if info.duplicates:
        notes.append(f"{info.duplicates:,} repeated rows remain in all totals. Confirm whether they are genuine duplicates.")
    for role, col in info.roles.items():
        missing = int(frame[col].isna().sum())
        if missing:
            notes.append(f"{col} has {missing:,} missing values. Its {role.lower()} total may be incomplete.")
        candidates = [c for c in info.numeric if normalized_name(c) in ROLE_NAMES[role]]
        if len(candidates) > 1:
            notes.append(f"Multiple possible {role.lower()} fields exist. Verify the selected field in analysis settings.")
    if len(set(info.roles.values())) < len(info.roles):
        notes.append("One field is assigned to multiple roles. Check the role settings.")
    if info.dates:
        notes.append("Calendar coverage depends on the source system. Date boundaries alone cannot establish completeness.")
    return notes


def verified_findings(frame: pd.DataFrame, info: Profile) -> list[Finding]:
    """Calculate findings from observed values, with the basis shown alongside each result."""
    findings = []
    for role, col in info.roles.items():
        values = frame[col].dropna()
        if len(values):
            total = format_number(float(values.sum()))
            findings.append(Finding(f"{role} total", f"Total {role.lower()} is {total}.",
                                    f"Sum of {col} across {len(values):,} non-missing rows. Repeated rows are included."))
    measure = info.roles.get("Revenue") or info.roles.get("Profit")
    category = preferred_category(frame, info)
    if measure and category:
        totals = frame.groupby(category, observed=True)[measure].sum(min_count=1).dropna()
        if len(totals) >= 2:
            leaders = totals[totals == totals.max()]
            label = ", ".join(str(v) for v in leaders.index[:3])
            suffix = " (tied)" if len(leaders) > 1 else ""
            findings.append(Finding("Leading group", f"{label}{suffix} has the highest observed {measure} total at {format_number(float(totals.max()))}.",
                                    f"Sum of {measure} by {category}; {int(frame[category].isna().sum()):,} rows with missing group labels excluded."))
    if measure and info.dates:
        date = info.dates[0]
        pairs = frame[[date, measure]].dropna()
        if not pairs.empty:
            months = pairs[date].dt.to_period("M")
            totals = pairs.groupby(months)[measure].sum(min_count=1).sort_index()
            if len(totals) >= 2:
                current, previous = totals.index[-1], totals.index[-2]
                start, end = pairs[date].min().normalize(), pairs[date].max().normalize()
                covered = start <= previous.start_time and end >= current.end_time.normalize()
                if current.ordinal - previous.ordinal == 1 and covered:
                    old, new = float(totals.iloc[-2]), float(totals.iloc[-1])
                    delta = new - old
                    change = f" ({delta / old * 100:+.1f}%)" if old > 0 else ""
                    findings.append(Finding("Monthly comparison", f"Observed {measure} changed by {format_number(delta)}{change} from {previous} to {current}.",
                                            f"{previous}: {format_number(old)}. {current}: {format_number(new)}. Calendar bounds are covered by the date span; completeness is unverified."))
                else:
                    findings.append(Finding("Latest observed month", f"{measure} totals {format_number(float(totals.iloc[-1]))} in {current}.",
                                            "A month-over-month change is withheld because adjacent full calendar boundaries are not covered."))
    return findings


def business_insights(frame: pd.DataFrame, info: Profile) -> list[str]:
    return [finding.summary for finding in verified_findings(frame, info)]


def calculated_recommendations(frame: pd.DataFrame, info: Profile) -> list[str]:
    suggestions = []
    revenue, profit = info.roles.get("Revenue"), info.roles.get("Profit")
    if revenue and profit and revenue != profit:
        paired = frame[[revenue, profit]].dropna()
        total_revenue = float(paired[revenue].sum())
        if total_revenue > 0:
            margin = float(paired[profit].sum()) / total_revenue * 100
            suggestions.append(f"Review costs and pricing against the {margin:.1f}% profit-to-revenue ratio on {len(paired):,} paired rows.")
    if revenue and info.categories:
        cat = preferred_category(frame, info)
        totals = frame.groupby(cat, observed=True)[revenue].sum(min_count=1).dropna()
        if len(totals) > 1:
            suggestions.append(f"Investigate what drives {totals.idxmax()} in {cat} before applying the same approach to lower-performing groups.")
    if info.missing or info.duplicates:
        suggestions.append("Review missing values and repeated records before using the totals for decisions.")
    if not suggestions:
        suggestions.append("Choose a business measure and a relevant grouping field in Chart explorer to investigate differences.")
    return suggestions


def chart_style(fig: go.Figure, title: str = "") -> go.Figure:
    fig.update_layout(
        template="plotly_white", title=None, colorway=COLORS, height=340,
        margin=dict(l=14, r=18, t=18, b=16), paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)", font=dict(family="Arial, sans-serif", color="#26364D", size=12),
        legend=dict(orientation="h", y=-0.2, x=0),
        hoverlabel=dict(bgcolor="white"),
        hovermode="closest",
        bargap=0.28,
    )
    fig.update_xaxes(showgrid=False, zeroline=False, automargin=True, linecolor="#DDE5EF")
    fig.update_yaxes(gridcolor="#E5EAF1", zerolinecolor="#CBD5E1", automargin=True)
    if title:
        fig.update_layout(title=title)
    return fig


def trend_chart(frame: pd.DataFrame, date: str, measure: str) -> go.Figure:
    series = frame.dropna(subset=[date]).set_index(date)[measure].resample("MS").sum(min_count=1)
    fig = go.Figure(go.Scatter(x=series.index, y=series.values, mode="lines+markers",
                               line=dict(color=COLORS[0], width=3, shape="linear"),
                               marker=dict(size=6), fill="tozeroy", fillcolor="rgba(8,127,140,0.10)",
                               hovertemplate="%{x|%b %Y}<br>%{y:,.2f}<extra></extra>"))
    fig.update_yaxes(title_text=measure)
    return chart_style(fig)


def breakdown_chart(frame: pd.DataFrame, category: str, measure: str) -> go.Figure:
    totals = frame.groupby(category, observed=True)[measure].sum(min_count=1).dropna().nlargest(10).sort_values()
    fig = go.Figure(go.Bar(x=totals.values, y=totals.index.astype(str), orientation="h",
                           marker=dict(color=COLORS[0]), hovertemplate="%{y}<br>%{x:,.2f}<extra></extra>"))
    fig.update_layout(xaxis_title=measure, yaxis_title=category)
    return chart_style(fig)


def aggregate_context(frame: pd.DataFrame, info: Profile) -> dict:
    """Bounded aggregate context for the optional external AI service."""
    numbers = {}
    for col in info.numeric[:20]:
        s = frame[col].dropna()
        if len(s):
            numbers[col] = {"count": int(s.count()), "sum": float(s.sum()), "mean": float(s.mean()),
                            "min": float(s.min()), "max": float(s.max())}
    context = {"rows": info.rows, "columns": info.columns, "missing_cells": info.missing,
               "duplicate_rows": info.duplicates, "column_names": list(frame.columns)[:80],
               "numeric_summary": numbers, "business_roles": info.roles}
    measures = list(info.roles.values())[:3]
    context["category_totals"] = []
    for cat in info.categories[:4]:
        for measure in measures:
            totals = frame.groupby(cat, observed=True)[measure].sum(min_count=1).dropna().nlargest(10)
            context["category_totals"].append({"category": cat, "measure": measure,
                                               "values": {str(k): float(v) for k, v in totals.items()}})
    if info.dates:
        context["monthly_totals"] = {}
        for measure in measures:
            s = frame.dropna(subset=[info.dates[0]]).set_index(info.dates[0])[measure].resample("MS").sum(min_count=1).dropna().tail(24)
            context["monthly_totals"][measure] = {str(k.date()): float(v) for k, v in s.items()}
    return context
