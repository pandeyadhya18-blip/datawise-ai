"""Descriptive analytics based on observed values and explicitly mapped metrics."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .analysis import Profile, normalized_name


@dataclass
class QualityScore:
    score: float
    completeness: float
    uniqueness: float


def quality_score(info: Profile) -> QualityScore:
    cells = info.rows * info.columns
    completeness = 1 - info.missing / cells if cells else 0.0
    uniqueness = 1 - info.duplicates / info.rows if info.rows else 0.0
    return QualityScore(100 * (0.6 * completeness + 0.4 * uniqueness),
                        100 * completeness, 100 * uniqueness)


def descriptive_statistics(frame: pd.DataFrame, info: Profile) -> pd.DataFrame:
    rows = []
    for col in info.numeric:
        s = frame[col].dropna()
        rows.append({"Field": col, "Count": len(s), "Mean": s.mean(), "Median": s.median(),
                     "Min": s.min(), "Max": s.max(), "Std dev (sample)": s.std(ddof=1)})
    return pd.DataFrame(rows, columns=["Field", "Count", "Mean", "Median", "Min", "Max", "Std dev (sample)"])


def outlier_summary(frame: pd.DataFrame, info: Profile) -> pd.DataFrame:
    rows = []
    for col in info.numeric:
        s = frame[col].dropna()
        if len(s) < 8:
            continue
        q1, q3 = s.quantile([0.25, 0.75])
        iqr = q3 - q1
        if iqr <= 0:
            continue
        low, high = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        count = int(((s < low) | (s > high)).sum())
        rows.append({"Field": col, "Lower fence": low, "Upper fence": high,
                     "Flagged": count, "Observed": len(s), "Flagged %": 100 * count / len(s)})
    return pd.DataFrame(rows, columns=["Field", "Lower fence", "Upper fence", "Flagged", "Observed", "Flagged %"])


def correlation_matrix(frame: pd.DataFrame, info: Profile, limit: int = 20) -> pd.DataFrame:
    """Pearson correlations use pairwise complete observations."""
    return frame[info.numeric[:limit]].corr(method="pearson", min_periods=5)


def dimension_field(frame: pd.DataFrame, kind: str) -> str | None:
    aliases = {
        "Product": ("product", "product name", "product id", "item", "item name"),
        "Region": ("region", "country", "city", "state", "territory", "location"),
        "Category": ("category", "product category", "segment", "department"),
        "Customer": ("customer id", "customer", "customer name", "client id", "client"),
    }
    for alias in aliases[kind]:
        for col in frame.columns:
            if normalized_name(col) == alias and frame[col].notna().any():
                return col
    return None


@dataclass
class BusinessView:
    title: str
    method: str
    table: pd.DataFrame


def business_views(frame: pd.DataFrame, info: Profile) -> list[BusinessView]:
    """Only aggregate metrics whose business meaning has been confirmed by the caller."""
    measure = info.roles.get("Revenue") or info.roles.get("Profit")
    if not measure:
        return []
    measures = list(dict.fromkeys(c for role in ("Revenue", "Profit") if (c := info.roles.get(role))))
    views = []
    for kind in ("Product", "Region", "Category"):
        dimension = dimension_field(frame, kind)
        if not dimension or dimension in measures:
            continue
        grouped = frame.dropna(subset=[dimension]).groupby(dimension, observed=True)[measures].sum(min_count=1)
        grouped = grouped.dropna(how="all").sort_values(measure, ascending=False).reset_index()
        if len(grouped) >= 2:
            views.append(BusinessView(f"{kind} performance", f"Sum of observed {', '.join(measures)} by {dimension}. Missing group labels excluded.",
                                      grouped.head(20)))
    customer = dimension_field(frame, "Customer")
    revenue = info.roles.get("Revenue")
    if customer and revenue and customer != revenue:
        customers = frame.dropna(subset=[customer, revenue]).groupby(customer, observed=True)[revenue].sum(min_count=1)
        if len(customers) >= 4:
            cuts = customers.quantile([0.25, 0.5, 0.75]).to_numpy()
            bands = np.searchsorted(cuts, customers.to_numpy(), side="left")
            table = pd.DataFrame({"Band": np.array(["Lower", "Middle", "Upper", "Highest"])[bands],
                                  "Sales": customers.to_numpy()}).groupby("Band", sort=False).agg(
                                      Customers=("Sales", "size"), Total=("Sales", "sum"), Mean=("Sales", "mean")).reset_index()
            views.append(BusinessView("Customer spend bands",
                                      f"Quartile cut points of total {revenue} per {customer}. Ties stay in the lower band. Only paired rows are included.",
                                      table))
    revenue, profit = info.roles.get("Revenue"), info.roles.get("Profit")
    if revenue and profit and revenue != profit:
        pairs = frame[[revenue, profit]].dropna()
        total = float(pairs[revenue].sum())
        if total > 0:
            margin = float(pairs[profit].sum()) / total * 100
            table = pd.DataFrame([{"Paired rows": len(pairs), "Revenue": total,
                                   "Profit": float(pairs[profit].sum()), "Profit / revenue %": margin}])
            views.append(BusinessView("Profitability", "Ratio of summed profit to summed revenue on rows with both values.", table))
    if info.dates:
        date = info.dates[0]
        pairs = frame[[date, *measures]].dropna(subset=[date])
        if not pairs.empty:
            table = pairs.groupby(pairs[date].dt.to_period("M"))[measures].sum(min_count=1).reset_index()
            table[date] = table[date].astype(str)
            views.append(BusinessView("Monthly performance", "Observed monthly sums. Calendar completeness is unverified.", table))
    return views


def anomaly_notes(frame: pd.DataFrame, info: Profile) -> list[str]:
    notes = []
    outliers = outlier_summary(frame, info)
    for row in outliers.itertuples(index=False, name=None):
        field, _, _, count, observed, _ = row
        if count:
            notes.append(f"{field}: {count:,} of {observed:,} values fall outside the 1.5×IQR fences.")
    profit = info.roles.get("Profit")
    if profit:
        count = int((frame[profit] < 0).sum())
        if count:
            notes.append(f"{count:,} rows have negative {profit}. Review returns and cost definitions.")
    return notes
