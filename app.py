from __future__ import annotations

import hashlib
import re
from html import escape
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from datawise.analysis import (
    COLORS, ROLE_NAMES, business_insights, calculate_sales, calculated_recommendations, chart_style, excel_sheets,
    format_number, load_dataset, normalized_name, profile, quality_notes, verified_findings,
)
from datawise.assistant import generate_ai, local_answer, setting
from datawise.report import build_report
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


with st.sidebar:
    st.markdown(BRAND, unsafe_allow_html=True)
    page = st.radio("Workspace", ["Overview", "Chart explorer", "AI studio", "Reports"], label_visibility="visible")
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
    base_info = profile(source_frame)
except Exception:
    st.error("This file could not be read. Check that it is a valid CSV or Excel workbook with a header row.")
    st.stop()

widget_id = hashlib.sha256(dataset_id.encode()).hexdigest()[:12]
overrides = {}
with st.sidebar:
    with st.expander("Analysis settings"):
        st.caption("Confirm which fields represent business metrics.")
        for role in ROLE_NAMES:
            options = ["Automatic", "Do not use"] + base_info.numeric
            selection = st.selectbox(role, options, key=f"role_{role}_{widget_id}")
            if selection == "Do not use":
                overrides[role] = None
            elif selection != "Automatic":
                overrides[role] = selection
        date_candidates = [c for c in source_frame.columns if c in base_info.dates or
                           re.search(r"\b(date|datetime|timestamp|time|day)\b", c.lower())]
        date_choice = st.selectbox("Primary date field", ["Automatic", "Do not use"] + date_candidates,
                                   key=f"date_field_{widget_id}")
        date_format = "Existing format"
        if date_choice in source_frame.columns and date_choice not in base_info.dates:
            date_format = st.selectbox("Date format", ["Existing format", "Day/month/year", "Month/day/year", "Year-month-day"],
                                       key=f"date_format_{widget_id}")

frame = source_frame.copy()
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
info = profile(frame, overrides)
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
                frame = frame[frame[group].isin(selected)].copy()
                filter_state.append((group, selected))
        if date_bounds:
            date = info.dates[0]
            first, last = date_bounds
            bounds = st.date_input("Date range", value=(first, last), min_value=first, max_value=last,
                                   key=f"filter_dates_{widget_id}")
            if len(bounds) == 2 and tuple(bounds) != (first, last):
                frame = frame[frame[date].dt.date.between(bounds[0], bounds[1])].copy()
                filter_state.append((date, tuple(bounds)))
if frame.empty:
    st.warning("No records match the selected filters. Change the filters in the sidebar.")
    st.stop()
info = profile(frame, overrides)
if date_choice == "Do not use":
    info.dates = []
elif date_choice in info.dates:
    info.dates = [date_choice]
analysis_id = hashlib.sha256(repr((dataset_id, overrides, date_choice, date_format, filter_state, calculation_state)).encode()).hexdigest()

if st.session_state.get("active_dataset") != analysis_id:
    st.session_state.active_dataset = analysis_id
    st.session_state.messages = []
    st.session_state.pop("ai_recommendations", None)
    st.session_state.pop("report_bytes", None)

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
    if info.roles:
        section("Business performance", "Key metrics")
        st.caption("Sum of selected fields · " + " / ".join(f"{role}: {field}" for role, field in info.roles.items()))
        if len(set(info.roles.values())) < len(info.roles):
            st.warning("A field is mapped to multiple roles. Check Analysis settings.")
        for col, (role, field) in zip(st.columns(len(info.roles)), info.roles.items()):
            with col:
                value = format_number(float(frame[field].sum(min_count=1)))
                kpi(role, value, f"Sum of {field}", COLORS[list(info.roles).index(role)])
    visuals = automatic_visuals(frame, info)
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
    findings = verified_findings(frame, info)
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
    with st.expander("Preview data and column types"):
        st.dataframe(frame.head(200), width="stretch")
        st.caption("Showing up to 200 rows.")
        st.dataframe(pd.DataFrame({"Column": frame.columns, "Type": frame.dtypes.astype(str).values,
                                   "Missing": frame.isna().sum().values}), width="stretch", hide_index=True)

elif page == "Chart explorer":
    section("Visual analysis", "Chart explorer", "Choose fields and aggregation to build an interactive view.")
    chart_type = st.selectbox("Chart type", ["Bar", "Line", "Scatter", "Histogram"], key=f"type_{widget_id}")
    if chart_type == "Histogram":
        x = st.selectbox("Numeric field", info.numeric or list(frame.columns), key=f"hist_{widget_id}")
        plot(chart_style(px.histogram(frame, x=x, color_discrete_sequence=COLORS)), "explore_hist")
    elif chart_type == "Scatter":
        x = st.selectbox("X axis", info.numeric or list(frame.columns), key=f"sx_{widget_id}")
        y = st.selectbox("Y axis", info.numeric or list(frame.columns), index=min(1, len(info.numeric or list(frame.columns))-1), key=f"sy_{widget_id}")
        plot(chart_style(px.scatter(frame.head(20000), x=x, y=y, color_discrete_sequence=COLORS)), "explore_scatter")
        if len(frame) > 20000:
            st.caption("Scatter plot displays the first 20,000 rows.")
    else:
        axes = info.dates + info.categories or list(frame.columns)
        a, b, c = st.columns(3)
        x = a.selectbox("Group or time field", axes, key=f"axis_{widget_id}")
        choices = ["Row count"] + info.numeric
        y = b.selectbox("Measure", choices, index=1 if info.numeric else 0, key=f"measure_{widget_id}")
        agg = c.selectbox("Aggregation", ["Sum", "Mean", "Median", "Min", "Max"], disabled=y == "Row count", key=f"agg_{widget_id}")
        period = None
        if x in info.dates:
            period = st.selectbox("Time grouping", ["Month", "Quarter", "Year", "Day"], key=f"period_{widget_id}")
        group = frame[x]
        if period:
            group = group.dt.to_period({"Month": "M", "Quarter": "Q", "Year": "Y", "Day": "D"}[period]).dt.to_timestamp()
        temp = pd.DataFrame({"Group": group})
        if y == "Row count":
            result = temp.groupby("Group", dropna=True).size().rename("Value").reset_index()
        else:
            temp["Value"] = frame[y]
            result = temp.groupby("Group", dropna=True)["Value"].agg(agg.lower()).dropna().reset_index()
        if not period and len(result) > 50:
            result = result.nlargest(50, "Value")
            st.caption("Showing the 50 groups with the largest values.")
        maker = px.bar if chart_type == "Bar" else px.line
        plot(chart_style(maker(result, x="Group", y="Value", color_discrete_sequence=COLORS,
                               labels={"Group": x, "Value": y if y == "Row count" else f"{agg} of {y}"})), "explore_group")
    with st.expander("View missing values by column"):
        missing = frame.isna().sum().rename("Missing").rename_axis("Column").reset_index()
        plot(chart_style(px.bar(missing, x="Column", y="Missing", color_discrete_sequence=COLORS)), "missing_chart")

elif page == "AI studio":
    section("Ask your data", "AI studio", "Explore questions with calculated answers or connect Gemini for broader analysis.")
    configured = bool(setting("GEMINI_API_KEY"))
    if configured:
        consent = st.checkbox("Use Gemini for this session", help="When enabled, questions and aggregate statistics, including some group labels, are sent to Google.")
        st.caption("Gemini receives column names, numeric summaries, selected group totals and monthly totals. Questions are also sent.")
    else:
        consent = False
        st.info("Gemini is not configured. Calculated answers are available now. See the README to add an API key.")
    if "messages" not in st.session_state:
        st.session_state.messages = []
    with st.container(border=True):
        st.markdown("#### Dataset conversation")
        st.caption("Try “What is total revenue?” or “Show top categories by profit.”")
        for message in st.session_state.messages:
            with st.chat_message(message["role"]):
                if message.get("source") == "gemini":
                    st.caption("AI interpretation · verify against calculated findings")
                st.write(message["content"])
        question = st.chat_input("Ask a question about this dataset")
        if question:
            st.session_state.messages.append({"role": "user", "content": question})
            source = "calculated"
            if consent:
                try:
                    answer = generate_ai(question, frame, info)
                    source = "gemini"
                except Exception:
                    answer = "Gemini could not respond. Calculated answer: " + local_answer(question, frame, info)
            else:
                answer = local_answer(question, frame, info)
            st.session_state.messages.append({"role": "assistant", "content": answer, "source": source})
            st.rerun()
    if st.button("Clear conversation"):
        st.session_state.messages = []
        st.rerun()
    section("Decision support", "Business recommendations", "Generate suggestions from the current dataset.")
    if st.button("Generate AI recommendations", disabled=not consent):
        try:
            with st.spinner("Generating recommendations…"):
                st.session_state.ai_recommendations = generate_ai(
                    "Provide 3 actionable business recommendations. Cite supporting aggregate figures and mention limitations.", frame, info)
            st.session_state.pop("report_bytes", None)
        except Exception:
            st.warning("Gemini could not generate recommendations. Check the app configuration and try again.")
    if st.session_state.get("ai_recommendations"):
        st.caption("AI suggestions · verify against calculated findings before acting")
        st.markdown(st.session_state.ai_recommendations)
    else:
        st.caption("Calculated suggestions")
        for suggestion in calculated_recommendations(frame, info):
            st.write("• " + suggestion)

elif page == "Reports":
    section("Export workspace", "Analysis reports", "Download a portable HTML report with charts, metrics and column profiles.")
    with st.container(border=True):
        st.write(f"**Dataset:** {dataset_name}")
        st.write(f"{info.rows:,} rows · {info.columns:,} columns")
        if "report_bytes" not in st.session_state:
            with st.spinner("Preparing report…"):
                report = build_report(frame, info, dataset_name, st.session_state.get("ai_recommendations", ""))
                st.session_state.report_bytes = report.encode("utf-8")
        st.download_button("Download HTML report", st.session_state.report_bytes, "datawise-report.html", "text/html",
                           type="primary", on_click="ignore")
        profile_csv = pd.DataFrame({"Column": frame.columns, "Type": frame.dtypes.astype(str).values,
                                    "Missing": frame.isna().sum().values}).to_csv(index=False)
        st.download_button("Download column profile CSV", profile_csv, "datawise-profile.csv", "text/csv", on_click="ignore")

st.markdown('<div class="dw-footer">DATAWISE AI · Analytics workspace</div>', unsafe_allow_html=True)
