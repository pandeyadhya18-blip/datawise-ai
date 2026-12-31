"""Evidence-backed observations and review actions for the analytics workspace."""

from dataclasses import dataclass

import pandas as pd

from .analysis import Profile, format_number
from .metrics import correlation_matrix, dimension_field, outlier_summary, quality_score


@dataclass
class Insight:
    title: str
    observation: str
    action: str
    method: str
    priority: int


def _number(value: float) -> str:
    return format_number(float(value))


def insight_brief(frame: pd.DataFrame, info: Profile) -> list[Insight]:
    """Rank review opportunities by explicit rules. No inferred causes or forecasts."""
    result = []
    revenue, profit = info.roles.get("Revenue"), info.roles.get("Profit")
    if revenue == profit:
        profit = None
    dimensions = list(dict.fromkeys(c for kind in ("Category", "Product", "Region")
                                     if (c := dimension_field(frame, kind)) and c not in info.roles.values()))
    for col in dimensions:
        if profit and not revenue:
            values = frame.groupby(col, observed=True)[profit].sum(min_count=1).dropna()
            negative = values[values < 0]
            if not negative.empty:
                worst = negative.idxmin()
                result.append(Insight(f"Loss-making {col} groups",
                    f"{len(negative):,} groups have negative observed {profit}; {worst} totals {_number(negative.min())}.",
                    f"Review transactions and cost allocation for {worst}.",
                    f"Sum of observed {profit} by {col}. Missing group labels are excluded.", 95))
        if revenue:
            values = frame.groupby(col, observed=True)[revenue].sum(min_count=1).dropna()
            if len(values) >= 2 and (values >= 0).all() and values.sum() > 0:
                leader = values.idxmax()
                share = float(values.max() / values.sum() * 100)
                result.append(Insight(
                    f"Revenue concentration by {col}",
                    f"{leader} accounts for {share:.1f}% of observed {revenue} across {len(values):,} groups.",
                    f"Review dependence on {leader} and compare demand and capacity across the other groups.",
                    f"Sum of {revenue} by {col}; share of the sum across non-missing group labels. Missing labels are excluded.",
                    60 + int(share / 10)))
        if revenue and profit:
            pairs = frame[[col, revenue, profit]].dropna()
            grouped = pairs.groupby(col, observed=True)[[revenue, profit]].sum(min_count=1)
            eligible = grouped[grouped[revenue] > 0].copy()
            if len(eligible) >= 2:
                margins = eligible[profit] / eligible[revenue] * 100
                low, high = margins.idxmin(), margins.idxmax()
                gap = float(margins.max() - margins.min())
                if gap > 0:
                    result.append(Insight(
                        f"Margin differences by {col}",
                        f"{low} has a {margins[low]:.1f}% profit-to-revenue ratio versus {margins[high]:.1f}% for {high}, a {gap:.1f} percentage-point gap.",
                        f"Compare pricing, costs and returns for {low} and {high} before changing decisions for these groups.",
                        f"Sum of {profit} divided by sum of {revenue}, using rows with both metrics and a group label. Groups with nonpositive revenue are excluded.",
                        75))
            if not grouped.empty:
                negative = grouped[grouped[profit] < 0]
                if not negative.empty:
                    worst = negative[profit].idxmin()
                    result.append(Insight(
                        f"Loss-making {col} groups",
                        f"{len(negative):,} groups have negative observed {profit}; {worst} totals {_number(negative.loc[worst, profit])}.",
                        f"Review transactions, refunds and cost allocation for {worst}.",
                        f"Sum of {profit} by {col} on rows with both {revenue} and {profit}.",
                        95))
    if revenue and info.dates:
        date = info.dates[0]
        pairs = frame[[date, revenue]].dropna()
        if not pairs.empty:
            monthly = pairs.groupby(pairs[date].dt.to_period("M"))[revenue].sum(min_count=1).sort_index()
            if len(monthly) >= 2:
                previous, latest = monthly.index[-2:]
                covered = (pairs[date].min().normalize() <= previous.start_time
                           and pairs[date].max().normalize() >= latest.end_time.normalize())
                if latest.ordinal == previous.ordinal + 1 and covered:
                    old, new = float(monthly.iloc[-2]), float(monthly.iloc[-1])
                    delta = new - old
                    change = f" ({delta / old * 100:+.1f}%)" if old > 0 else ""
                    result.append(Insight(
                        "Latest observed monthly change",
                        f"{revenue} changed by {_number(delta)}{change} from {previous} to {latest}.",
                        "Check source coverage and compare group contributions before attributing the change to a cause.",
                        f"Observed monthly sums of {revenue}. Calendar boundaries are covered by the date span; source completeness is unverified.",
                        85 if delta < 0 else 72))
    score = quality_score(info)
    for row in outlier_summary(frame, info).itertuples(index=False, name=None):
        field, _, _, count, observed, percent = row
        if count:
            result.append(Insight(f"Unusual values in {field}",
                f"{count:,} of {observed:,} observed values ({percent:.1f}%) lie outside the IQR fences.",
                f"Check flagged {field} values against the source before treating them as errors.",
                "Values outside Q1 − 1.5×IQR and Q3 + 1.5×IQR. At least eight observations and positive IQR required.", 48))
    if len(info.numeric) >= 2:
        matrix = correlation_matrix(frame, info)
        candidates = [(abs(float(matrix.iloc[i, j])), i, j) for i in range(len(matrix))
                      for j in range(i) if pd.notna(matrix.iloc[i, j])]
        if candidates:
            strength, i, j = max(candidates)
            if strength >= .6:
                a, b, r = matrix.index[i], matrix.columns[j], float(matrix.iloc[i, j])
                result.append(Insight("Strong observed relationship",
                    f"{a} and {b} have a Pearson correlation of {r:.2f}.",
                    "Inspect the paired observations and check for outliers or shared drivers.",
                    "Pearson correlation on at least five paired observations. Correlation does not establish causation.", 40))
    if not result and info.categories:
        col = info.categories[0]
        counts = frame[col].value_counts()
        if not counts.empty:
            result.append(Insight(f"Most frequent {col}",
                f"{counts.index[0]} appears in {int(counts.iloc[0]):,} of {int(counts.sum()):,} labelled rows.",
                f"Review the distribution of {col} before making comparisons.",
                f"Count of non-missing {col} labels in the current view.", 40))
    if info.missing or info.duplicates:
        result.append(Insight(
            "Data quality needs review",
            f"{info.missing:,} missing cells and {info.duplicates:,} repeated rows were found.",
            "Check the source for incomplete fields and genuine duplicate transactions before using totals.",
            f"Completeness is {score.completeness:.1f}%. Repeated rows beyond the first are counted and remain in totals.",
            90))
    return sorted(result, key=lambda item: -item.priority)
