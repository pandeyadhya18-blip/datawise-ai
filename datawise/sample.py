import numpy as np
import pandas as pd


def sample_dataset() -> pd.DataFrame:
    """Create repeatable example transactions for the demo workspace."""
    rng = np.random.default_rng(42)
    size = 1200
    months = pd.date_range("2024-01-01", periods=18, freq="MS")
    counts = np.linspace(50, 83, len(months)).astype(int)
    counts[-1] += size - int(counts.sum())
    dates = pd.DatetimeIndex([
        month + pd.Timedelta(int(rng.integers(0, month.days_in_month)), unit="D")
        for month, count in zip(months, counts) for _ in range(count)
    ])
    category = rng.choice(["Technology", "Furniture", "Office supplies"], size, p=[0.34, 0.28, 0.38])
    units = rng.integers(1, 9, size)
    base = pd.Series(category).map({"Technology": 165, "Furniture": 112, "Office supplies": 42}).to_numpy()
    growth = 1 + np.asarray((dates - pd.Timestamp("2024-01-01")).days) / 1800
    revenue = np.round(units * base * rng.uniform(0.75, 1.35, size) * growth, 2)
    profit = np.round(revenue * rng.uniform(0.08, 0.28, size), 2)
    return pd.DataFrame({
        "Order ID": [f"DW-{i:05d}" for i in range(1, size + 1)],
        "Order Date": dates,
        "Region": rng.choice(["North", "South", "East", "West"], size),
        "Category": category,
        "Units": units,
        "Revenue": revenue,
        "Profit": profit,
    }).sort_values("Order Date").reset_index(drop=True)
