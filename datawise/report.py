from html import escape

import pandas as pd

from .analysis import Profile, business_insights, breakdown_chart, calculated_recommendations, trend_chart


def build_report(frame: pd.DataFrame, info: Profile, dataset_name: str, recommendations: str = "") -> str:
    def e(value):
        return escape(str(value), quote=True)

    rows = "".join(
        f"<tr><td>{e(c)}</td><td>{e(frame[c].dtype)}</td><td>{int(frame[c].isna().sum()):,}</td>"
        f"<td>{int(frame[c].nunique()):,}</td></tr>" for c in frame.columns
    )
    insights = "".join(f"<li>{e(s)}</li>" for s in business_insights(frame, info)) or "<li>No recognized business metrics found.</li>"
    charts = []
    measure = info.roles.get("Revenue") or info.roles.get("Profit")
    if measure and info.dates:
        charts.append(("Monthly trend", trend_chart(frame, info.dates[0], measure)))
    if measure and info.categories:
        charts.append(("Group breakdown", breakdown_chart(frame, info.categories[0], measure)))
    chart_html = "".join(f"<h2>{e(title)}</h2>" + fig.to_html(full_html=False, include_plotlyjs=i == 0)
                         for i, (title, fig) in enumerate(charts))
    if recommendations:
        rec_html = f"<h2>AI recommendations</h2><p>{e(recommendations).replace(chr(10), '<br>')}</p>"
    else:
        suggestions = "".join(f"<li>{e(s)}</li>" for s in calculated_recommendations(frame, info))
        rec_html = f"<h2>Calculated suggestions</h2><ul>{suggestions}</ul>"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>DATAWISE AI report</title><style>
body{{font:16px/1.55 system-ui,sans-serif;color:#17243a;background:#f6f8fc;margin:0}}
main{{max-width:1000px;margin:32px auto;padding:32px;background:white;border-radius:16px}}
h1,h2{{color:#17334a}} .tag{{color:#087f8c;font-weight:700;letter-spacing:.12em}}
.stats{{display:flex;gap:16px;flex-wrap:wrap}} .stat{{background:#edf5f6;padding:14px 20px;border-radius:10px}}
table{{border-collapse:collapse;width:100%}}td,th{{text-align:left;padding:9px;border-bottom:1px solid #dce3ed}}
</style></head><body><main><div class="tag">DATAWISE AI</div><h1>Dataset analysis report</h1>
<p>{e(dataset_name)}</p><div class="stats">
<div class="stat">Rows<br><strong>{info.rows:,}</strong></div>
<div class="stat">Columns<br><strong>{info.columns:,}</strong></div>
<div class="stat">Missing cells<br><strong>{info.missing:,}</strong></div>
<div class="stat">Duplicate rows<br><strong>{info.duplicates:,}</strong></div></div>
<h2>Business insights</h2><ul>{insights}</ul>{rec_html}{chart_html}
<h2>Column profile</h2><table><thead><tr><th>Column</th><th>Type</th><th>Missing</th><th>Distinct</th></tr></thead>
<tbody>{rows}</tbody></table></main></body></html>"""
