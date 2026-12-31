from __future__ import annotations

import hashlib
import re
from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st
import plotly.graph_objects as go

from datawise.analysis import (
    COLORS, ROLE_NAMES, business_insights, calculate_sales, calculated_recommendations, chart_style, excel_sheets,
    format_number, load_dataset, normalized_name, profile, quality_notes, verified_findings,
)
from datawise.assistant import explain_calculation, plan_question, setting
from datawise.report import build_report
from datawise.charts import AGGREGATIONS, CHART_TYPES, ChartQuery, build_chart, recommended_types
from datawise.exports import METHODOLOGY, analysis_tables, build_pdf
from datawise.metrics import (anomaly_notes, business_views, correlation_matrix, descriptive_statistics,
                              outlier_summary, quality_score)
from datawise.query import answer_from_plan, answer_question
from datawise.insights import insight_brief
from datawise.language import simple_answer
from datawise.sample import sample_dataset
from datawise.visuals import automatic_visuals, hero_visual

ROOT = Path(__file__).parent
st.set_page_config(page_title="DATAWISE AI | Analytics workspace", page_icon="📊", layout="wide")
st.markdown((ROOT / "assets" / "style.css").read_text(encoding="utf-8"), unsafe_allow_html=True)

BRAND = """<div class="dw-brand"><div class="dw-logo">
<svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true">
<path d="M4 20V13M10 20V8M16 20V11M22 20V4" stroke="white" stroke-width="3.4" stroke-linecap="round"/>
</svg></div><div><strong>DATAWISE AI</strong><small>Analytics workspace</small></div></div>"""
def section(kicker: str, title: str, description: str = ""):
    st.markdown(f'<div class="dw-section">{escape(kicker)}</div><div class="dw-heading">{escape(title)}</div>'
                f'<div class="dw-sub">{escape(description)}</div>', unsafe_allow_html=True)


def hero(frame, info, name):
    st.markdown(f"""<div class="dw-hero"><div class="dw-hero-copy">
    <div class="dw-kicker"><span class="dw-live-dot"></span> Analytics workspace</div><h1>DATAWISE AI</h1>
    <p>Explore your data through transparent calculations and automatically selected visualizations.</p>
    <div class="dw-hero-source">Current dataset <strong>{escape(name)}</strong></div>
    </div>{hero_visual(frame, info)}</div>""", unsafe_allow_html=True)


def kpi(label: str, value: str, note: str, color: str):
    st.markdown(f'<div class="dw-kpi" style="--accent:{color}"><div class="dw-kpi-label"><span class="dw-kpi-dot" style="background:{color}"></span>'
                f'{escape(label)}</div><div class="dw-kpi-value">{escape(value)}</div>'
                f'<div class="dw-kpi-note">{escape(note)}</div></div>', unsafe_allow_html=True)


def plot(fig, key):
    st.plotly_chart(fig, width="stretch", key=key, config={"displaylogo": False})


def show_insight(item):
    with st.container(border=True):
        st.markdown(f"**{item.title}**")
        st.write(item.observation)
        st.write("Suggested review · " + item.action)
        with st.expander("Calculation basis"):
            st.write(item.method)


def show_answer(message, index):
    st.write(message["content"])
    if message.get("ai_note"):
        st.caption(message["ai_note"])
    if message.get("method"):
        st.caption("Calculation basis · " + message["method"])
    for item in message.get("insights") or []:
        show_insight(item)
    table = message.get("table")
    if table is not None and not table.empty:
        if message.get("chart") and len(table.columns) >= 2:
            x, y = table.columns[:2]
            if message["chart"] == "line":
                figure = go.Figure(go.Scatter(x=table[x], y=table[y], mode="lines+markers", line_color=COLORS[0]))
            else:
                figure = go.Figure(go.Bar(x=table[x].astype(str), y=table[y], marker_color=COLORS[0]))
            figure.update_layout(xaxis_title=str(x), yaxis_title=str(y), height=280)
            plot(chart_style(figure), f"answer_chart_{index}")
        with st.expander("Calculated values"):
            st.dataframe(table, width="stretch", hide_index=True)
    if message.get("interpretation"):
        st.caption("AI interpretation · review against calculated values")
        st.write(message["interpretation"])
    if message.get("ai_error"):
        st.warning(message["ai_error"])


with st.sidebar:
    st.markdown(BRAND, unsafe_allow_html=True)
    page = st.radio("Workspace", ["Overview", "Data profile", "Business intelligence", "Chart explorer", "AI studio", "Reports"],
                    label_visibility="visible")
    st.divider()
    st.markdown("#### Data source")
    if "upload_version" not in st.session_state:
        st.session_state.upload_version = 0
    uploaded = st.file_uploader("Upload CSV or Excel", type=["csv", "xlsx", "xls"],
                                key=f"upload_{st.session_state.upload_version}",
                                help="Maximum file size is 50 MB.")
    if st.button("Use sample dataset", width="stretch"):
        st.session_state.upload_version += 1
        st.rerun()
    st.caption("CSV, XLSX and XLS files · up to 50 MB")

try:
    if uploaded is None:
        dataset_id, dataset_name = "sample", "Sample sales dataset"
        if st.session_state.get("loaded_id") != dataset_id:
            st.session_state.frame = sample_dataset()
            st.session_state.loaded_id = dataset_id
    else:
        content = uploaded.getvalue()
        digest = hashlib.sha256(content).hexdigest()
        sheet = 0
        if Path(uploaded.name).suffix.lower() in {".xlsx", ".xls"}:
            if st.session_state.get("sheet_list_id") != digest:
                st.session_state.sheet_list = excel_sheets(content)
                st.session_state.sheet_list_id = digest
            with st.sidebar:
                sheet = st.selectbox("Excel worksheet", st.session_state.sheet_list, key=f"sheet_{digest}")
        dataset_id, dataset_name = f"v3:{digest}:{sheet}:{uploaded.name}", uploaded.name
        if st.session_state.get("loaded_id") != dataset_id:
            st.session_state.frame = load_dataset(content, uploaded.name, sheet)
            st.session_state.loaded_id = dataset_id
    source_frame = st.session_state.frame
    if st.session_state.get("base_profile_id") != dataset_id:
        st.session_state.base_profile = profile(source_frame)
        st.session_state.base_profile_id = dataset_id
    base_info = st.session_state.base_profile
except Exception as exc:
    st.error(f"Could not read the dataset ({type(exc).__name__}). Check the file format and header row.")
    st.stop()

widget_id = hashlib.sha256(dataset_id.encode()).hexdigest()[:12]
overrides = dict.fromkeys(ROLE_NAMES)
with st.sidebar:
    with st.expander("Analysis settings"):
        st.caption("Confirm field meaning and whether row values can be added before using business totals.")
        confirmed = st.checkbox("Confirm business metric meanings", value=dataset_id == "sample", key=f"confirm_{widget_id}")
        st.caption("Suggested fields · " + (", ".join(f"{k}: {v}" for k, v in base_info.roles.items()) or "None"))
        for role in ROLE_NAMES:
            options = ["Automatic", "Do not use"] + base_info.numeric
            selection = st.selectbox(role, options, key=f"role_{role}_{widget_id}")
            if confirmed:
                overrides[role] = base_info.roles.get(role) if selection == "Automatic" else (
                    None if selection == "Do not use" else selection)
        date_candidates = [c for c in source_frame.columns if c in base_info.dates or
                           re.search(r"\b(date|datetime|timestamp|time|day)\b", c.lower())]
        date_choice = st.selectbox("Primary date field", ["Automatic", "Do not use"] + date_candidates,
                                   key=f"date_field_{widget_id}")
        date_format = "Existing format"
        if date_choice in source_frame.columns and date_choice not in base_info.dates:
            date_format = st.selectbox("Date format", ["Existing format", "Day/month/year", "Month/day/year", "Year-month-day"],
                                       key=f"date_format_{widget_id}")

frame = source_frame.copy(deep=False)
calculation_state = None
with st.sidebar:
    with st.expander("Calculated sales"):
        st.caption("Optionally calculate sales from quantity and unit price.")
        derive = st.checkbox("Create a sales field", disabled=len(base_info.numeric) < 2, key=f"derive_{widget_id}")
        if derive:
            numbers = base_info.numeric
            def default_field(aliases, fallback):
                return next((i for i, col in enumerate(numbers) if normalized_name(col) in aliases), fallback)
            price = st.selectbox("Unit price", numbers, index=default_field(("unit price", "price", "selling price"), 0),
                                 key=f"price_{widget_id}")
            quantity = st.selectbox("Quantity", numbers, index=default_field(("quantity", "qty", "units"), 1),
                                    key=f"quantity_{widget_id}")
            mode_label = st.selectbox("Discount convention", ["No discount", "Fraction (0–1)", "Percent (0–100)", "Amount per row"],
                                      key=f"discount_mode_{widget_id}")
            mode = {"No discount": "none", "Fraction (0–1)": "fraction", "Percent (0–100)": "percent",
                    "Amount per row": "amount"}[mode_label]
            discount = None
            if mode != "none":
                discount = st.selectbox("Discount field", numbers, key=f"discount_{widget_id}")
            formula = f"{price} × {quantity}"
            if mode in ("fraction", "percent"):
                formula += f" × (1 − {discount}{' / 100' if mode == 'percent' else ''})"
            elif mode == "amount":
                formula += f" − {discount}"
            st.caption("Formula · " + formula)
            calculation_state = (price, quantity, discount, mode)
            try:
                sales = calculate_sales(frame, price, quantity, discount, mode)
            except ValueError as exc:
                st.warning(str(exc))
                st.stop()
            calculated_col = "Calculated sales"
            while calculated_col in frame.columns:
                calculated_col += " (new)"
            frame[calculated_col] = sales
            frame.attrs["import_notes"] = [*frame.attrs.get("import_notes", []), f"{calculated_col} = {formula}."]
            overrides["Revenue"] = calculated_col
if date_choice in frame.columns and date_format != "Existing format":
    fmt = {"Day/month/year": "%d/%m/%Y", "Month/day/year": "%m/%d/%Y", "Year-month-day": "%Y-%m-%d"}[date_format]
    parsed = pd.to_datetime(frame[date_choice], format=fmt, errors="coerce")
    if parsed.notna().sum() == frame[date_choice].notna().sum():
        frame[date_choice] = parsed
    else:
        st.sidebar.warning("The selected date format does not match every value. The field was left unchanged.")
working_id = hashlib.sha256(repr((dataset_id, overrides, date_choice, date_format, calculation_state)).encode()).hexdigest()
if st.session_state.get("working_profile_id") != working_id:
    st.session_state.working_profile = profile(frame, overrides)
    st.session_state.working_profile_id = working_id
info = st.session_state.working_profile
if date_choice == "Do not use":
    info.dates = []
elif date_choice in info.dates:
    info.dates = [date_choice]

filter_state = []
date_bounds = None
if info.dates and frame[info.dates[0]].notna().any():
    date = info.dates[0]
    date_bounds = (frame[date].min().date(), frame[date].max().date())
with st.sidebar:
    with st.expander("Filter dataset"):
        st.caption("Filters apply to charts, insights, chat and reports.")
        group = st.selectbox("Group field", ["All records"] + info.categories, key=f"filter_group_{widget_id}")
        if group in info.categories:
            choices = sorted(frame[group].dropna().unique().tolist(), key=str)
            selected = st.multiselect("Keep groups", choices, key=f"filter_values_{widget_id}_{group}")
            if selected:
                frame = frame[frame[group].isin(selected)].copy(deep=False)
                filter_state.append((group, selected))
        if date_bounds:
            date = info.dates[0]
            first, last = date_bounds
            bounds = st.date_input("Date range", value=(first, last), min_value=first, max_value=last,
                                   key=f"filter_dates_{widget_id}")
            if len(bounds) == 2 and tuple(bounds) != (first, last):
                frame = frame[frame[date].dt.date.between(bounds[0], bounds[1])].copy(deep=False)
                filter_state.append((date, tuple(bounds)))
if frame.empty:
    st.warning("No records match the selected filters. Change the filters in the sidebar.")
    st.stop()
analysis_id = hashlib.sha256(repr((dataset_id, overrides, date_choice, date_format, filter_state, calculation_state)).encode()).hexdigest()
if st.session_state.get("view_profile_id") != analysis_id:
    st.session_state.view_profile = profile(frame, overrides)
    st.session_state.view_profile_id = analysis_id
info = st.session_state.view_profile
if date_choice == "Do not use":
    info.dates = []
elif date_choice in info.dates:
    info.dates = [date_choice]

if st.session_state.get("active_dataset") != analysis_id:
    st.session_state.active_dataset = analysis_id
    st.session_state.messages = []
    st.session_state.pop("query_focus", None)
    st.session_state.pop("ai_recommendations", None)
    st.session_state.pop("report_bytes", None)
    st.session_state.pop("pdf_bytes", None)
    st.session_state.pop("export_tables", None)
    st.session_state.pop("studio_brief_v2", None)

with st.sidebar:
    st.divider()
    st.markdown('<span class="dw-pill">Dataset loaded</span>', unsafe_allow_html=True)
    st.write(dataset_name)
    st.caption(f"{info.rows:,} of {len(source_frame):,} rows · {info.columns:,} columns")

if page == "Overview":
    hero(frame, info, dataset_name)
    section("Workspace overview", "Dataset health", "A quick view of the structure and quality of your current data.")
    for col, values in zip(st.columns(4), [
        ("Total rows", f"{info.rows:,}", "Records in dataset", "#087f8c"),
        ("Columns", f"{info.columns:,}", "Data fields", "#5269c9"),
        ("Missing values", f"{info.missing:,}", f"{100 * info.missing / (info.rows * info.columns):.1f}% of cells", "#e49a43"),
        ("Duplicate rows", f"{info.duplicates:,}", "Repeated records", "#a076c4"),
    ]):
        with col:
            kpi(*values)
    score = quality_score(info)
    with st.container(border=True):
        a, b = st.columns([1, 3])
        with a:
            kpi("Quality indicator", f"{score.score:.1f}/100", "Completeness and uniqueness", "#087f8c")
        with b:
            st.progress(score.score / 100)
            st.caption(f"Completeness {score.completeness:.1f}% · Unique rows {score.uniqueness:.1f}%. "
                       "Score = 60% completeness + 40% unique-row share. It does not measure factual accuracy.")
    if info.roles:
        section("Business performance", "Key metrics")
        st.caption("Sum of selected fields · " + " / ".join(f"{role}: {field}" for role, field in info.roles.items()))
        if len(set(info.roles.values())) < len(info.roles):
            st.warning("A field is mapped to multiple roles. Check Analysis settings.")
        for col, (role, field) in zip(st.columns(len(info.roles)), info.roles.items()):
            with col:
                value = format_number(float(frame[field].sum(min_count=1)))
                kpi(role, value, f"Sum of {field}", COLORS[list(info.roles).index(role)])
    if st.session_state.get("overview_cache_id") != analysis_id:
        st.session_state.overview_cache = (automatic_visuals(frame, info), verified_findings(frame, info),
                                           anomaly_notes(frame, info))
        st.session_state.overview_cache_id = analysis_id
    visuals, findings, alerts = st.session_state.overview_cache
    if visuals:
        section("Visual analysis", "Visual highlights", "Charts are selected from the fields and values in your current view.")
        for row_start in range(0, len(visuals), 2):
            selected_visuals = visuals[row_start:row_start + 2]
            row = st.columns(len(selected_visuals))
            for column, visual in zip(row, selected_visuals):
                with column:
                    with st.container(border=True):
                        st.markdown(f'<div class="dw-visual-kind">{escape(visual.kind)}</div>'
                                    f'<div class="dw-visual-title">{escape(visual.title)}</div>'
                                    f'<div class="dw-visual-note">{escape(visual.note)}</div>', unsafe_allow_html=True)
                        plot(visual.figure, f"auto_{row_start}_{visual.kind}")
    section("Calculated findings", "Business insights", "Automatically calculated from the current dataset.")
    import_warnings = [n for n in quality_notes(frame, info) if any(
        term in n for term in ("ambiguous", "mixed numeric", "infinite", "multiple roles"))]
    if import_warnings:
        st.warning("Some fields need review. Open Data quality and assumptions for details.")
    if findings:
        for finding in findings:
            with st.expander(f"{finding.title} · {finding.summary}"):
                st.caption(f"Calculation basis · {finding.evidence}")
    else:
        st.info("No recognized business metrics were found. Use Chart explorer to inspect your fields.")
    with st.expander("Data quality and assumptions"):
        notes = quality_notes(frame, info)
        if notes:
            for note in notes:
                st.write("• " + note)
        else:
            st.write("No common quality issues were detected in this view.")
        st.caption("Totals assume each row is additive. Displayed values may be rounded. Confirm units, field meanings and source completeness.")
    if alerts:
        with st.expander(f"Anomaly review · {len(alerts)} flags"):
            for alert in alerts:
                st.write("• " + alert)
            st.caption("IQR flags are unusual values for review. They do not establish errors.")
    with st.expander("Preview data and column types"):
        st.dataframe(frame.head(200), width="stretch")
        st.caption("Showing up to 200 rows.")
        st.dataframe(pd.DataFrame({"Column": frame.columns, "Type": frame.dtypes.astype(str).values,
                                   "Missing": frame.isna().sum().values}), width="stretch", hide_index=True)

elif page == "Data profile":
    section("Data diagnostics", "Data profile", "Inspect observed values and the methods behind quality flags.")
    st.markdown("#### Column types and completeness")
    st.dataframe(pd.DataFrame({"Field": frame.columns, "Type": frame.dtypes.astype(str).values,
                               "Missing": frame.isna().sum().values, "Distinct": frame.nunique().values}),
                 width="stretch", hide_index=True)
    if info.numeric:
        st.markdown("#### Descriptive statistics")
        st.dataframe(descriptive_statistics(frame, info), width="stretch", hide_index=True)
        st.caption("Standard deviation uses the sample formula with n − 1 in the denominator.")
        st.markdown("#### Outlier review")
        outliers = outlier_summary(frame, info)
        if not outliers.empty:
            st.dataframe(outliers, width="stretch", hide_index=True)
        else:
            st.info("No numeric fields meet the minimum of eight values and positive IQR.")
        st.caption("Fences are Q1 − 1.5×IQR and Q3 + 1.5×IQR. Flagged values are retained.")
    if len(info.numeric) >= 2:
        st.markdown("#### Correlation")
        matrix = build_chart(frame, info, ChartQuery("Correlation matrix"))
        plot(matrix.figure, "profile_corr")
        st.caption(matrix.note + " Correlation does not establish causation.")
    with st.expander("Data cleaning review"):
        for note in quality_notes(frame, info):
            st.write("• " + note)
        st.write("Review flagged values against the source before changing or removing records.")

elif page == "Business intelligence":
    section("Business analysis", "Business intelligence", "Performance views use confirmed additive metrics.")
    if not info.roles:
        st.info("Confirm business metric meanings in Analysis settings to enable business views.")
    else:
        views = business_views(frame, info)
        for view in views:
            with st.container(border=True):
                st.markdown(f"#### {view.title}")
                st.caption(view.method)
                st.dataframe(view.table, width="stretch", hide_index=True)
                if view.title == "Monthly performance":
                    x = view.table.columns[0]
                    figure = go.Figure()
                    for i, col in enumerate(view.table.columns[1:]):
                        figure.add_scatter(x=view.table[x], y=view.table[col], mode="lines+markers",
                                           name=col, line_color=COLORS[i % len(COLORS)])
                    plot(chart_style(figure), "business_monthly")
        if not views:
            st.info("No supported product, location, category or customer grouping was found.")
        st.markdown("#### Risks and opportunities to review")
        for note in anomaly_notes(frame, info):
            st.write("• " + note)
        for suggestion in calculated_recommendations(frame, info):
            st.write("• " + suggestion)
        st.caption("Suggestions identify review opportunities from observed totals. They do not establish causes.")

elif page == "Chart explorer":
    section("Visual analysis", "Chart explorer", "Build an interactive view from validated fields and aggregations.")
    recommended = recommended_types(info)
    if recommended:
        st.caption("Suggested for this dataset · " + " / ".join(recommended))
    types = list(dict.fromkeys([*recommended, *CHART_TYPES]))
    kind = st.selectbox("Chart type", types, key=f"type_{widget_id}")
    x = y = group = None
    agg, period, fields = "Sum", "Month", ()
    if kind == "Correlation matrix":
        fields = tuple(st.multiselect("Numeric fields", info.numeric, default=info.numeric[:min(8, len(info.numeric))],
                                      key=f"corr_fields_{widget_id}"))
    else:
        if kind in ("Pie", "Donut", "Box", "Heatmap", "Bar"):
            dimensions = list(dict.fromkeys(info.categories + info.dates))
        else:
            dimensions = list(dict.fromkeys(info.dates + info.categories))
        if kind in ("Histogram", "Scatter"):
            x_fields = info.numeric
        elif kind == "Box":
            x_fields = dimensions or list(frame.columns)
        else:
            x_fields = dimensions or list(frame.columns)
        if not x_fields:
            st.info("This chart needs a numeric field.")
            st.stop()
        x = st.selectbox("X axis", x_fields, key=f"cx_{widget_id}_{kind}")
        if kind in ("Scatter", "Box"):
            if not info.numeric:
                st.info("This chart needs a numeric Y field.")
                st.stop()
            if kind == "Scatter" and len(info.numeric) < 2:
                st.info("Scatter plots need two numeric fields.")
                st.stop()
            y = st.selectbox("Y axis", info.numeric, index=1 if kind == "Scatter" else 0, key=f"cy_{widget_id}_{kind}")
        elif kind != "Histogram":
            measures = ["Record count", *info.numeric]
            y = st.selectbox("Measure", measures, index=1 if info.numeric else 0, key=f"cm_{widget_id}_{kind}")
            agg_choices = (["Count"] if y == "Record count" else
                           ["Sum"] if kind in ("Pie", "Donut") else list(AGGREGATIONS[:-1]))
            default = 0 if y in info.roles.values() else min(1, len(agg_choices) - 1)
            agg = st.selectbox("Aggregation", agg_choices, index=default, key=f"ca_{widget_id}_{kind}_{y}")
        if kind not in ("Pie", "Donut"):
            groups = [None] + [c for c in info.categories if c != x]
            group = st.selectbox("Grouping field", groups, index=1 if kind == "Heatmap" and len(groups) > 1 else 0,
                                 format_func=lambda v: v or "No grouping",
                                 key=f"cg_{widget_id}_{kind}")
        if x in info.dates and kind not in ("Scatter", "Box", "Histogram"):
            period = st.selectbox("Time grouping", ["Month", "Quarter", "Year", "Day"], key=f"cp_{widget_id}_{kind}")
        if y == "Record count":
            y, agg = None, "Count"
    try:
        result = build_chart(frame, info, ChartQuery(kind, x, y, group, agg, period, fields))
        plot(result.figure, f"explorer_{kind}")
        st.caption(result.note)
        if result.table is not None:
            with st.expander("Calculated chart data"):
                st.dataframe(result.table, width="stretch")
    except ValueError as exc:
        st.info(str(exc))

elif page == "AI studio":
    section("Ask your data", "AI studio", "Explore calculated findings, ask follow-up questions and review evidence behind suggestions.")
    configured = bool(setting("GEMINI_API_KEY"))
    if configured:
        consent = st.checkbox("Use Gemini for this session")
        st.caption("When enabled, questions, field names and calculated summaries or tables may be sent to Google.")
    else:
        consent = False
        st.info("Calculated analysis is active. Gemini interpretation is optional and is not configured.")
    if "studio_brief_v2" not in st.session_state:
        st.session_state.studio_brief_v2 = insight_brief(frame, info)
    brief = st.session_state.studio_brief_v2
    section("Calculated findings", "Business insights", "Review the evidence and suggested actions for this view.")
    if brief:
        insight_cols = st.columns(2)
        for i, item in enumerate(brief[:4]):
            with insight_cols[i % 2]:
                show_insight(item)
    else:
        st.info("Confirm business metrics or review the data profile to enable review priorities.")
    if "messages" not in st.session_state:
        st.session_state.messages = []
    with st.container(border=True):
        st.markdown("#### Dataset conversation")
        st.caption("Ask in English or common Hinglish. Answers use the current filtered view.")
        prompts = ["Explain the dataset", "Show business insights", "What issues need review?"]
        if info.roles.get("Revenue"):
            prompts.append("What is total revenue?")
        if info.roles.get("Profit") and info.categories:
            prompts.append("Show top 3 categories by profit" if "Category" in frame.columns else "What is total profit?")
        prompt_cols = st.columns(2)
        selected_prompt = None
        for i, prompt in enumerate(prompts):
            if prompt_cols[i % 2].button(prompt, key=f"studio_prompt_{i}", width="stretch"):
                selected_prompt = prompt
        for index, message in enumerate(st.session_state.messages):
            with st.chat_message(message["role"]):
                show_answer(message, index)
        question = st.chat_input("Ask a question about this dataset") or selected_prompt
        if question:
            st.session_state.messages.append({"role": "user", "content": question})
            answer = answer_question(question, frame, info, st.session_state.get("query_focus"))
            planning_note = None
            if consent and answer.text.startswith("Name a confirmed metric") and not re.search(
                r"\d|\b(?:in|for|where|when|since|last|this|between|why|forecast|predict)\b", question.lower()
            ):
                try:
                    with st.spinner("Interpreting the question…"):
                        answer = answer_from_plan(plan_question(question, info), frame, info)
                    planning_note = "Gemini interpreted the question. The calculation was performed locally."
                except Exception as exc:
                    planning_note = f"Gemini interpretation was unavailable ({type(exc).__name__})."
            if answer.focus:
                st.session_state.query_focus = answer.focus
            else:
                st.session_state.pop("query_focus", None)
            message = {"role": "assistant", "content": simple_answer(question, answer.text), "method": answer.method,
                       "table": answer.table, "chart": answer.chart, "insights": answer.insights}
            if planning_note:
                message["ai_note"] = planning_note
            if consent and answer.method and not planning_note:
                try:
                    evidence = answer.text
                    if answer.table is not None:
                        evidence += "\n" + answer.table.head(12).iloc[:, :8].to_csv(index=False)
                    if answer.insights:
                        evidence += "\n" + "\n".join(f"{i.observation} {i.action}" for i in answer.insights)
                    message["interpretation"] = explain_calculation(question, evidence, answer.method)
                except Exception as exc:
                    message["ai_error"] = f"Gemini interpretation unavailable ({type(exc).__name__}). The calculated answer is shown."
            st.session_state.messages.append(message)
            st.session_state.messages = st.session_state.messages[-20:]
            st.rerun()
    if st.button("Clear conversation"):
        st.session_state.messages = []
        st.session_state.pop("query_focus", None)
        st.rerun()
    section("Decision support", "AI recommendations", "Optionally interpret the calculated findings with Gemini.")
    if st.button("Generate AI recommendations", disabled=not consent or not brief):
        try:
            with st.spinner("Generating recommendations…"):
                evidence = " ".join(f"{i.observation} {i.action}" for i in brief)
                st.session_state.ai_recommendations = explain_calculation(
                    "Suggest actions based on these findings.", evidence,
                    "Calculated review signals from the current filtered view.")
            st.session_state.pop("report_bytes", None)
            st.session_state.pop("pdf_bytes", None)
        except Exception:
            st.warning("Gemini could not generate recommendations. Check the app configuration and try again.")
    if st.session_state.get("ai_recommendations"):
        st.caption("AI suggestions · verify against calculated findings before acting")
        st.markdown(st.session_state.ai_recommendations)

elif page == "Reports":
    section("Export workspace", "Analysis reports", "Download a presentation summary or the calculated tables behind it.")
    with st.container(border=True):
        st.write(f"**Dataset:** {dataset_name}")
        st.write(f"{info.rows:,} rows · {info.columns:,} columns")
        if "report_bytes" not in st.session_state:
            with st.spinner("Preparing report…"):
                report = build_report(frame, info, dataset_name, st.session_state.get("ai_recommendations", ""))
                st.session_state.report_bytes = report.encode("utf-8")
        st.download_button("Download HTML report", st.session_state.report_bytes, "datawise-report.html", "text/html",
                           type="primary", on_click="ignore")
        if "pdf_bytes" not in st.session_state:
            st.session_state.pdf_bytes = build_pdf(frame, info, dataset_name, st.session_state.get("ai_recommendations", ""))
        st.download_button("Download PDF report", st.session_state.pdf_bytes, "datawise-report.pdf", "application/pdf",
                           on_click="ignore")
        if "export_tables" not in st.session_state:
            st.session_state.export_tables = analysis_tables(frame, info)
        tables = st.session_state.export_tables
        table_name = st.selectbox("Analysis table", list(tables), key=f"export_table_{widget_id}")
        table = tables[table_name]
        st.dataframe(table, width="stretch", hide_index=True)
        st.download_button("Download analysis CSV", table.to_csv(index=False), "datawise-analysis.csv", "text/csv",
                           on_click="ignore")
        profile_csv = pd.DataFrame({"Column": frame.columns, "Type": frame.dtypes.astype(str).values,
                                    "Missing": frame.isna().sum().values}).to_csv(index=False)
        st.download_button("Download column profile CSV", profile_csv, "datawise-profile.csv", "text/csv", on_click="ignore")

st.markdown('<div class="dw-footer">DATAWISE AI · Analytics workspace</div>', unsafe_allow_html=True)
