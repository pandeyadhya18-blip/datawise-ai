"""Validated chart queries shared by the explorer and tests."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from .analysis import COLORS, Profile, chart_style
from .metrics import correlation_matrix

CHART_TYPES = ("Bar", "Line", "Area", "Pie", "Donut", "Histogram", "Scatter", "Box", "Heatmap", "Correlation matrix")
AGGREGATIONS = ("Sum", "Mean", "Median", "Min", "Max", "Count")


@dataclass
class ChartQuery:
    kind: str
    x: str | None = None
    y: str | None = None
    group: str | None = None
    aggregation: str = "Sum"
    period: str = "Month"
    fields: tuple[str, ...] = ()


@dataclass
class ChartResult:
    figure: go.Figure
    note: str
    table: pd.DataFrame | None = None


def recommended_types(info: Profile) -> list[str]:
    types = []
    if info.dates and info.numeric:
        types.extend(["Line", "Area"])
    if info.categories:
        types.append("Bar")
    if info.numeric:
        types.append("Histogram")
    if len(info.numeric) >= 2:
        types.extend(["Scatter", "Correlation matrix"])
    if info.numeric and info.categories:
        types.append("Box")
    return types


def build_chart(frame: pd.DataFrame, info: Profile, query: ChartQuery) -> ChartResult:
    q = query
    if q.kind not in CHART_TYPES:
        raise ValueError("Choose a supported chart type.")
    if q.kind == "Correlation matrix":
        fields = list(q.fields or tuple(info.numeric[:20]))
        if not 2 <= len(fields) <= 20 or any(c not in info.numeric for c in fields):
            raise ValueError("Select 2 to 20 numeric fields.")
        matrix = correlation_matrix(frame, Profile(info.rows, info.columns, info.missing, info.duplicates,
                                                   fields, info.dates, info.categories, info.roles))
        fig = go.Figure(go.Heatmap(z=matrix.to_numpy(), x=fields, y=fields, zmin=-1, zmax=1,
                                   colorscale="RdBu", reversescale=True, colorbar_title="Pearson r",
                                   hovertemplate="%{y} / %{x}: %{z:.3f}<extra></extra>"))
        return ChartResult(chart_style(fig), "Pearson correlation, pairwise complete rows, minimum 5 pairs. Constant fields have no correlation.", matrix)
    if q.x not in frame.columns:
        raise ValueError("Choose an X field.")
    if q.group and (q.group not in frame.columns or q.group == q.x):
        raise ValueError("Choose a grouping field different from X.")
    if q.kind in ("Histogram", "Scatter", "Box"):
        if q.kind == "Histogram" and q.x not in info.numeric:
            raise ValueError("Histogram X must be numeric.")
        if q.kind in ("Scatter", "Box") and q.y not in info.numeric:
            raise ValueError("Choose a numeric Y field.")
        if q.kind == "Scatter" and q.x not in info.numeric:
            raise ValueError("Scatter X must be numeric.")
        columns = list(dict.fromkeys([q.x, *([q.y] if q.kind != "Histogram" else []), *([q.group] if q.group else [])]))
        data = frame[columns].dropna()
        if data.empty:
            raise ValueError("No complete rows match these fields.")
        if q.group and data[q.group].nunique() > 20:
            raise ValueError("Choose a grouping field with at most 20 values or filter the dataset.")
        if q.kind == "Box" and data[q.x].nunique() > 30:
            raise ValueError("Choose a box plot X field with at most 30 values.")
        if q.kind == "Histogram":
            edges = np.histogram_bin_edges(data[q.x].to_numpy(), bins=30)
            fig = go.Figure()
            groups = data.groupby(q.group, observed=True) if q.group else [("All records", data)]
            for i, (label, part) in enumerate(groups):
                counts, _ = np.histogram(part[q.x], bins=edges)
                centers = (edges[:-1] + edges[1:]) / 2
                bounds = np.column_stack([edges[:-1], edges[1:]])
                fig.add_bar(x=centers, y=counts, width=np.diff(edges), name=str(label),
                            marker_color=COLORS[i % len(COLORS)], customdata=bounds,
                            hovertemplate="%{customdata[0]:,.3g} – %{customdata[1]:,.3g}<br>Rows: %{y:,}<extra>%{fullData.name}</extra>")
            fig.update_layout(barmode="overlay")
            fig.update_xaxes(title_text=q.x)
            fig.update_yaxes(title_text="Records")
            return ChartResult(chart_style(fig), f"Counts across {len(data):,} complete rows in 30 shared bins.")
        if q.kind == "Box":
            keys = list(dict.fromkeys([q.x, *([q.group] if q.group else [])]))
            groups = data.groupby(keys, observed=True)
            if groups.ngroups > 60:
                raise ValueError("Choose fields with at most 60 box groups.")
            fig = go.Figure()
            rows = []
            for i, (label, part) in enumerate(groups):
                s = part[q.y]
                q1, median, q3 = s.quantile([.25, .5, .75])
                iqr = q3 - q1
                inside = s[(s >= q1 - 1.5 * iqr) & (s <= q3 + 1.5 * iqr)]
                if inside.empty:
                    continue
                fig.add_trace(go.Box(name=str(label), q1=[q1], median=[median], q3=[q3],
                                     lowerfence=[inside.min()], upperfence=[inside.max()],
                                     marker_color=COLORS[i % len(COLORS)]))
                rows.append({"Group": str(label), "Q1": q1, "Median": median, "Q3": q3,
                             "Lower whisker": inside.min(), "Upper whisker": inside.max(), "Count": len(s)})
            fig.update_yaxes(title_text=q.y)
            return ChartResult(chart_style(fig), "Linear quartiles and 1.5×IQR whiskers. Individual outlier points are not shown.",
                               pd.DataFrame(rows))
        shown = data.sample(n=min(5000, len(data)), random_state=42)
        fig = px.scatter(shown, x=q.x, y=q.y, color=q.group, color_discrete_sequence=COLORS)
        return ChartResult(chart_style(fig), f"{len(shown):,} of {len(data):,} complete rows shown.")
    if q.aggregation not in AGGREGATIONS:
        raise ValueError("Choose a supported aggregation.")
    if q.kind in ("Pie", "Donut") and q.aggregation not in ("Sum", "Count"):
        raise ValueError("Pie and donut charts require Sum or Count to represent parts of a total.")
    if q.aggregation != "Count" and q.y not in info.numeric:
        raise ValueError("Choose a numeric measure or Count.")
    if q.kind in ("Pie", "Donut") and q.group:
        raise ValueError("Pie and donut charts do not support a second grouping field.")
    if q.kind == "Heatmap" and not q.group:
        raise ValueError("Heatmap requires a second grouping field.")
    x = frame[q.x]
    if q.x in info.dates:
        freq = {"Day": "D", "Month": "M", "Quarter": "Q", "Year": "Y"}.get(q.period)
        if not freq:
            raise ValueError("Choose a valid time period.")
        x = x.dt.to_period(freq).dt.to_timestamp()
    data = pd.DataFrame({"X": x})
    keys = ["X"]
    if q.group:
        data["Group"] = frame[q.group]
        keys.append("Group")
    if q.aggregation == "Count":
        result = data.dropna(subset=keys).groupby(keys, observed=True).size().rename("Value").reset_index()
        label = "Record count"
    else:
        data["Value"] = frame[q.y]
        grouped = data.dropna(subset=keys).groupby(keys, observed=True)["Value"]
        values = grouped.sum(min_count=1) if q.aggregation == "Sum" else grouped.agg(q.aggregation.lower())
        result = values.dropna().reset_index()
        label = f"{q.aggregation} of {q.y}"
    if result.empty:
        raise ValueError("No observed values remain for this chart.")
    group_limit = 50 if q.kind == "Heatmap" else 12
    if q.group and result["Group"].nunique() > group_limit:
        raise ValueError(f"Choose a grouping field with at most {group_limit} values or filter the dataset.")
    note = f"{label} by {q.x}" + (f" and {q.group}." if q.group else ".")
    if result["X"].nunique() > 50:
        raise ValueError("This chart has more than 50 X values. Filter the data or use a coarser time period.")
    if q.kind in ("Pie", "Donut"):
        if len(result) > 12 or (result["Value"] < 0).any() or result["Value"].sum() <= 0:
            raise ValueError("Pie charts require at most 12 groups and nonnegative values with a positive total.")
        fig = px.pie(result, names="X", values="Value", hole=.55 if q.kind == "Donut" else 0,
                     color_discrete_sequence=COLORS)
    elif q.kind == "Heatmap":
        if result["Group"].nunique() > 50:
            raise ValueError("Heatmap requires at most 50 values per axis.")
        matrix = result.pivot(index="Group", columns="X", values="Value")
        fig = go.Figure(go.Heatmap(z=matrix.to_numpy(), x=matrix.columns, y=matrix.index,
                                   colorscale="Teal", colorbar_title=label,
                                   hovertemplate="%{x} / %{y}: %{z:,.2f}<extra></extra>"))
    else:
        maker = {"Bar": px.bar, "Line": px.line, "Area": px.area}[q.kind]
        fig = maker(result.sort_values("X", key=lambda s: s.astype(str) if s.dtype == object else s),
                    x="X", y="Value", color="Group" if q.group else None,
                    color_discrete_sequence=COLORS, labels={"X": q.x, "Value": label, "Group": q.group or ""})
        if q.kind == "Area" and q.group:
            note += " Grouped areas are stacked."
    return ChartResult(chart_style(fig), note + " Missing grouping fields and measures are excluded.", result)
