from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import PurePath

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

COLORS = ["#087F8C", "#5269C9", "#F2A65A", "#43AA8B", "#A076C4", "#DA6A83"]
ROLE_NAMES = {
    "Revenue": ("revenue", "sales", "sales amount", "total sales", "net sales", "turnover", "amount", "income"),
    "Profit": ("profit", "net profit", "gross profit", "total profit", "earnings", "margin amount"),
    "Units": ("units", "quantity", "qty", "units sold", "quantity sold"),
}


def normalized_name(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(value).lower()))


def excel_sheets(content: bytes) -> list[str]:
    with pd.ExcelFile(io.BytesIO(content)) as workbook:
        return workbook.sheet_names


def load_dataset(content: bytes, filename: str, sheet: str | int = 0) -> pd.DataFrame:
    extension = PurePath(filename).suffix.lower()
    if not content:
        raise ValueError("The file is empty.")
    if extension == ".csv":
        def read_csv(encoding: str) -> pd.DataFrame:
            header = pd.read_csv(io.BytesIO(content), encoding=encoding, nrows=0)
            identifiers = {c: "string" for c in header.columns
                           if re.search(r"\b(id|code|zip|postal|phone)\b", normalized_name(c))}
            return pd.read_csv(io.BytesIO(content), encoding=encoding, dtype=identifiers)

        try:
            frame = read_csv("utf-8-sig")
        except UnicodeDecodeError:
            frame = read_csv("cp1252")
    elif extension in {".xlsx", ".xls"}:
        frame = pd.read_excel(io.BytesIO(content), sheet_name=sheet)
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
    for col in frame.select_dtypes(include="object").columns:
        name = normalized_name(col)
        values = frame[col]
        if re.search(r"\b(date|datetime|timestamp|time|day)\b", name):
            parsed = pd.to_datetime(values, errors="coerce", format="mixed", utc=True)
            if parsed.notna().sum() >= max(1, values.notna().sum() * 0.9):
                frame[col] = parsed.dt.tz_convert(None)
                continue
        if re.search(r"\b(id|code|zip|postal|phone)\b", name):
            continue
        if values.dropna().astype(str).str.match(r"^0\d+").any():
            continue
        cleaned = values.astype("string").str.replace(r"[$£€₹]", "", regex=True).str.strip()
        cleaned = cleaned.str.replace(r"(?<=\d),(?=\d{3}(?:\D|$))", "", regex=True)
        numeric = pd.to_numeric(cleaned, errors="coerce")
        if numeric.notna().sum() >= max(1, values.notna().sum() * 0.95):
            frame[col] = numeric.astype(float)
    for col in frame.select_dtypes(include="number").columns:
        frame[col] = frame[col].replace([np.inf, -np.inf], np.nan)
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


def profile(frame: pd.DataFrame) -> Profile:
    numeric = [c for c in frame.select_dtypes(include="number").columns
               if not re.search(r"\b(id|code|zip|postal|phone)\b", normalized_name(c))]
    dates = list(frame.select_dtypes(include=["datetime", "datetimetz"]).columns)
    categories = [c for c in frame.columns if c not in numeric + dates
                  and not re.search(r"\b(id|code|zip|postal|phone)\b", normalized_name(c))
                  and 1 < frame[c].nunique(dropna=True) <= 50]
    roles = {}
    for role, aliases in ROLE_NAMES.items():
        for alias in aliases:
            match = next((c for c in numeric if normalized_name(c) == alias), None)
            if match is not None:
                roles[role] = match
                break
    return Profile(len(frame), len(frame.columns), int(frame.isna().sum().sum()),
                   int(frame.duplicated().sum()), numeric, dates, categories, roles)


def format_number(value: float) -> str:
    if not np.isfinite(value):
        return "—"
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}"


def business_insights(frame: pd.DataFrame, info: Profile) -> list[str]:
    insights = []
    for role, col in info.roles.items():
        if frame[col].notna().any():
            insights.append(f"Total {role.lower()} is {format_number(float(frame[col].sum()))} across the dataset.")
    measure = info.roles.get("Revenue") or info.roles.get("Profit")
    if measure and info.categories:
        category = info.categories[0]
        totals = frame.groupby(category, observed=True)[measure].sum(min_count=1).dropna()
        if len(totals):
            insights.append(f"{totals.idxmax()} leads {category} by {measure} at {format_number(float(totals.max()))}.")
    if measure and info.dates:
        monthly = frame.dropna(subset=[info.dates[0]]).set_index(info.dates[0])[measure].resample("MS").sum(min_count=1).dropna()
        if len(monthly) >= 2:
            last, previous = float(monthly.iloc[-1]), float(monthly.iloc[-2])
            if previous != 0:
                change = (last - previous) / abs(previous) * 100
                insights.append(f"Latest observed month {monthly.index[-1]:%b %Y}: {measure} changed {change:+.1f}% versus the previous observed month.")
    if info.missing:
        insights.append(f"{info.missing:,} cells are missing. Review completeness before drawing conclusions.")
    if info.duplicates:
        insights.append(f"{info.duplicates:,} duplicate rows may affect totals.")
    return insights


def calculated_recommendations(frame: pd.DataFrame, info: Profile) -> list[str]:
    suggestions = []
    revenue, profit = info.roles.get("Revenue"), info.roles.get("Profit")
    if revenue and profit:
        total_revenue = float(frame[revenue].sum())
        if total_revenue > 0:
            margin = float(frame[profit].sum()) / total_revenue * 100
            suggestions.append(f"Review costs and pricing against the current {margin:.1f}% profit-to-revenue ratio.")
    if revenue and info.categories:
        cat = info.categories[0]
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
        template="plotly_white", title=None, colorway=COLORS, height=350,
        margin=dict(l=12, r=12, t=18, b=12), paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)", font=dict(family="Arial, sans-serif", color="#26364D", size=12),
        legend=dict(orientation="h", y=-0.2, x=0),
        hoverlabel=dict(bgcolor="white"),
    )
    fig.update_xaxes(showgrid=False, zeroline=False)
    fig.update_yaxes(gridcolor="#E5EAF1", zeroline=False)
    if title:
        fig.update_layout(title=title)
    return fig


def trend_chart(frame: pd.DataFrame, date: str, measure: str) -> go.Figure:
    series = frame.dropna(subset=[date]).set_index(date)[measure].resample("MS").sum(min_count=1)
    fig = go.Figure(go.Scatter(x=series.index, y=series.values, mode="lines+markers",
                               line=dict(color=COLORS[0], width=3, shape="spline"),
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
