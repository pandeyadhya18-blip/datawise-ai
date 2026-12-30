from html import escape

import pandas as pd

from .analysis import Profile, calculated_recommendations, quality_notes, verified_findings
from .exports import METHODOLOGY, analysis_tables
from .metrics import anomaly_notes, quality_score
from .visuals import automatic_visuals


def build_report(frame: pd.DataFrame, info: Profile, dataset_name: str, recommendations: str = "") -> str:
    def e(value):
        return escape(str(value), quote=True)

    rows = "".join(
        f"<tr><td>{e(c)}</td><td>{e(frame[c].dtype)}</td><td>{int(frame[c].isna().sum()):,}</td>"
        f"<td>{int(frame[c].nunique()):,}</td></tr>" for c in frame.columns
    )
    insights = "".join(f"<li><strong>{e(f.title)}</strong> · {e(f.summary)}<br><small>{e(f.evidence)}</small></li>"
                       for f in verified_findings(frame, info)) or "<li>No recognized business metrics found.</li>"
    charts = automatic_visuals(frame, info)
    chart_html = "".join(f"<h2>{e(v.title)}</h2><p>{e(v.note)}</p>" + v.figure.to_html(full_html=False, include_plotlyjs=i == 0)
                         for i, v in enumerate(charts))
    notes = "".join(f"<li>{e(n)}</li>" for n in quality_notes(frame, info))
    mappings = ", ".join(f"{role}: {col}" for role, col in info.roles.items()) or "No business roles selected"
    score = quality_score(info)
    issues = "".join(f"<li>{e(n)}</li>" for n in anomaly_notes(frame, info)) or "<li>No IQR or negative-profit flags.</li>"
    tables = analysis_tables(frame, info)
    table_html = "".join(f'<h3>{e(title)}</h3><div class="table-wrap">' + table.head(30).to_html(index=False, border=0, escape=True) + "</div>"
                         for title, table in tables.items() if not table.empty)
    if recommendations:
        rec_html = f"<h2>AI recommendations</h2><p>AI interpretation. Verify against the calculated findings.</p><p>{e(recommendations).replace(chr(10), '<br>')}</p>"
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
.table-wrap{{overflow-x:auto}}
</style></head><body><main><div class="tag">DATAWISE AI</div><h1>Dataset analysis report</h1>
<p>{e(dataset_name)}</p><div class="stats">
<div class="stat">Rows<br><strong>{info.rows:,}</strong></div>
<div class="stat">Columns<br><strong>{info.columns:,}</strong></div>
<div class="stat">Missing cells<br><strong>{info.missing:,}</strong></div>
<div class="stat">Duplicate rows<br><strong>{info.duplicates:,}</strong></div>
<div class="stat">Quality indicator<br><strong>{score.score:.1f}/100</strong></div></div>
<h2>Business insights</h2><ul>{insights}</ul><p>Metric mappings · {e(mappings)}</p>
<h2>Data quality and assumptions</h2><ul>{notes}</ul><h3>Issues to review</h3><ul>{issues}</ul>
<h2>Methodology</h2><p>{e(METHODOLOGY)}</p>{rec_html}{chart_html}
<h2>Analysis tables</h2><p>Tables show up to 30 rows each.</p>{table_html}
<h2>Column profile</h2><table><thead><tr><th>Column</th><th>Type</th><th>Missing</th><th>Distinct</th></tr></thead>
<tbody>{rows}</tbody></table></main></body></html>"""
