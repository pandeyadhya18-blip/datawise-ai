from dataclasses import dataclass
from html import escape

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from .analysis import COLORS, Profile, breakdown_chart, chart_style, format_number, preferred_category


@dataclass
class Visual:
    kind: str
    title: str
    note: str
    figure: go.Figure


def primary_measure(info: Profile) -> str | None:
    return info.roles.get("Revenue") or info.roles.get("Profit") or info.roles.get("Units")


def time_series(frame: pd.DataFrame, date: str, measure: str):
    pairs = frame[[date, measure]].dropna()
    if pairs.empty:
        return None
    span = (pairs[date].max() - pairs[date].min()).days
    freq, label = ("D", "day") if span <= 60 else (("MS", "month") if span <= 1096 else ("YS", "year"))
    series = pairs.set_index(date)[measure].resample(freq).sum(min_count=1)
    return series, label


def automatic_visuals(frame: pd.DataFrame, info: Profile) -> list[Visual]:
    measure = primary_measure(info) or (info.numeric[0] if info.numeric else None)
    if not measure:
        category = preferred_category(frame, info)
        if not category:
            return []
        counts = frame[category].value_counts().head(10).sort_values()
        fig = go.Figure(go.Bar(x=counts.values, y=counts.index.astype(str), orientation="h",
                               marker_color=COLORS[0], hovertemplate="%{y}: %{x:,}<extra></extra>"))
        return [Visual("Frequency", f"Records by {category}", "Top 10 non-missing groups.", chart_style(fig))]
    visuals = []
    if info.dates and measure in info.roles.values():
        result = time_series(frame, info.dates[0], measure)
        if result is not None:
            series, unit = result
            fig = go.Figure(go.Scatter(
                x=series.index, y=series.values, mode="lines+markers", connectgaps=False,
                line=dict(color=COLORS[0], width=3), marker=dict(size=6, color=COLORS[0]),
                fill="tozeroy", fillcolor="rgba(8,127,140,0.09)",
                hovertemplate="%{x|%d %b %Y}<br>%{y:,.2f}<extra></extra>"))
            fig.update_yaxes(title_text=measure)
            visuals.append(Visual("Time series", f"{measure} over time",
                                  f"Sum per {unit} using {info.dates[0]}. Gaps indicate missing periods.", chart_style(fig)))
    category = preferred_category(frame, info)
    if category and measure in info.roles.values():
        totals = frame.groupby(category, observed=True)[measure].sum(min_count=1).dropna()
        if len(totals) >= 2:
            fig = breakdown_chart(frame, category, measure)
            visuals.append(Visual("Group comparison", f"{measure} by {category}",
                                  f"Top {min(10, len(totals))} groups by sum. Missing group labels are excluded.", fig))
    values = frame[measure].dropna()
    if len(values) >= 5 and values.nunique() >= 3:
        bins = int(np.clip(np.ceil(np.sqrt(len(values))), 5, 40))
        fig = go.Figure(go.Histogram(x=values, nbinsx=bins, marker_color=COLORS[1],
                                    hovertemplate="Range: %{x}<br>Rows: %{y:,}<extra></extra>"))
        fig.update_xaxes(title_text=measure)
        fig.update_yaxes(title_text="Records")
        visuals.append(Visual("Distribution", f"Distribution of {measure}",
                              f"Based on {len(values):,} non-missing values. Each bar represents a value range.", chart_style(fig)))
    other = next((c for c in [info.roles.get("Profit"), *info.numeric] if c and c != measure), None)
    if other:
        pairs = frame[[measure, other]].dropna()
        if len(pairs) >= 5 and pairs[measure].nunique() > 1 and pairs[other].nunique() > 1:
            shown = pairs.sample(n=min(4000, len(pairs)), random_state=42)
            fig = go.Figure(go.Scattergl(x=shown[other], y=shown[measure], mode="markers",
                                        marker=dict(color=COLORS[1], size=7, opacity=.55),
                                        hovertemplate=f"{other}: %{{x:,.2f}}<br>{measure}: %{{y:,.2f}}<extra></extra>"))
            fig.update_xaxes(title_text=other)
            fig.update_yaxes(title_text=measure)
            note = f"{len(shown):,} of {len(pairs):,} paired rows shown."
            visuals.append(Visual("Relationship", f"{measure} and {other}", note, chart_style(fig)))
    return visuals


def hero_visual(frame: pd.DataFrame, info: Profile) -> str:
    """Small chart made from the current data, with no invented values."""
    measure = primary_measure(info)
    if not measure or not info.dates:
        return ""
    result = time_series(frame, info.dates[0], measure)
    if result is None:
        return ""
    series, unit = result
    valid = series.dropna()
    if len(valid) < 2:
        return ""
    # Preserve gaps in the miniature chart.
    low, high = float(valid.min()), float(valid.max())
    scale = high - low or 1
    points = []
    for i, value in enumerate(series.values):
        if pd.isna(value):
            points.append(None)
        else:
            points.append((12 + i * 276 / max(1, len(series) - 1), 104 - (float(value) - low) / scale * 76))
    segments, segment = [], []
    for point in points + [None]:
        if point is None:
            if segment:
                segments.append(segment)
                segment = []
        else:
            segment.append(point)
    paths = []
    for segment in segments:
        coords = " ".join(f"{x:.1f},{y:.1f}" for x, y in segment)
        paths.append(f'<polyline points="{coords}" fill="none" stroke="#76E4D1" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>')
    x, y = next(p for p in reversed(points) if p is not None)
    return f"""<div class="dw-hero-chart">
    <div class="dw-chart-caption"><span>Observed {escape(measure)}</span><b>By {unit}</b></div>
    <svg viewBox="0 0 300 120" role="img" aria-label="Observed {escape(measure, quote=True)} by {unit}">
    <g stroke="#B5D5E0" stroke-opacity=".18" stroke-width="1">
    <path d="M12 28H288M12 53H288M12 78H288M12 104H288"/>
    <path d="M12 15V104M81 15V104M150 15V104M219 15V104M288 15V104"/></g>
    {''.join(paths)}<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="#A5F3E4" stroke="#173C50" stroke-width="2"/>
    </svg></div>"""
