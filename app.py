from __future__ import annotations

import hashlib
from html import escape
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from datawise.analysis import (
    COLORS, breakdown_chart, business_insights, calculated_recommendations, chart_style, excel_sheets,
    format_number, load_dataset, profile, trend_chart,
)
from datawise.assistant import generate_ai, local_answer, setting
from datawise.report import build_report
from datawise.sample import sample_dataset

ROOT = Path(__file__).parent
st.set_page_config(page_title="DATAWISE AI | Analytics workspace", page_icon="📊", layout="wide")
st.markdown((ROOT / "assets" / "style.css").read_text(encoding="utf-8"), unsafe_allow_html=True)

BRAND = """<div class="dw-brand"><div class="dw-logo">
<svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true">
<path d="M4 20V13M10 20V8M16 20V11M22 20V4" stroke="white" stroke-width="3.4" stroke-linecap="round"/>
</svg></div><div><strong>DATAWISE AI</strong><small>Analytics workspace</small></div></div>"""
ART = """<svg class="dw-art" viewBox="0 0 300 155" aria-hidden="true">
<defs><linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#58dbcb" stop-opacity=".42"/>
<stop offset="1" stop-color="#58dbcb" stop-opacity="0"/></linearGradient></defs>
<g stroke="#a8d5df" stroke-opacity=".16" stroke-width="1">
<path d="M8 25H292M8 55H292M8 85H292M8 115H292M8 145H292"/>
<path d="M25 12V145M75 12V145M125 12V145M175 12V145M225 12V145M275 12V145"/></g>
<path d="M8 120L45 99L77 107L115 71L151 83L190 48L223 57L265 22L292 29V145H8Z" fill="url(#area)"/>
<path d="M8 120L45 99L77 107L115 71L151 83L190 48L223 57L265 22L292 29" fill="none" stroke="#75e1d3" stroke-width="3" stroke-linejoin="round"/>
<g fill="#a5f4e7" stroke="#185262" stroke-width="2"><circle cx="45" cy="99" r="5"/><circle cx="115" cy="71" r="5"/>
<circle cx="190" cy="48" r="5"/><circle cx="265" cy="22" r="5"/></g></svg>"""


def section(kicker: str, title: str, description: str = ""):
    st.markdown(f'<div class="dw-section">{escape(kicker)}</div><div class="dw-heading">{escape(title)}</div>'
                f'<div class="dw-sub">{escape(description)}</div>', unsafe_allow_html=True)


def hero():
    st.markdown(f"""<div class="dw-hero"><div class="dw-hero-copy">
    <div class="dw-kicker">Intelligent analytics</div><h1>DATAWISE AI</h1>
    <p>Turn your datasets into clear insights, interactive visualizations and smarter business decisions.</p>
    </div>{ART}</div>""", unsafe_allow_html=True)


def kpi(label: str, value: str, note: str, color: str):
    st.markdown(f'<div class="dw-kpi"><div class="dw-kpi-label"><span class="dw-kpi-dot" style="background:{color}"></span>'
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
        dataset_id, dataset_name = f"{digest}:{sheet}:{uploaded.name}", uploaded.name
        if st.session_state.get("loaded_id") != dataset_id:
            st.session_state.frame = load_dataset(content, uploaded.name, sheet)
            st.session_state.loaded_id = dataset_id
    frame = st.session_state.frame
    info = profile(frame)
except Exception:
    st.error("This file could not be read. Check that it is a valid CSV or Excel workbook with a header row.")
    st.stop()

if st.session_state.get("active_dataset") != dataset_id:
    st.session_state.active_dataset = dataset_id
    st.session_state.messages = []
    st.session_state.pop("ai_recommendations", None)
    st.session_state.pop("report_bytes", None)

widget_id = hashlib.sha256(dataset_id.encode()).hexdigest()[:12]
with st.sidebar:
    st.divider()
    st.markdown('<span class="dw-pill">Dataset loaded</span>', unsafe_allow_html=True)
    st.write(dataset_name)
    st.caption(f"{info.rows:,} rows · {info.columns:,} columns")

if page == "Overview":
    hero()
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
        for col, (role, field) in zip(st.columns(len(info.roles)), info.roles.items()):
            with col:
                value = format_number(float(frame[field].sum(min_count=1)))
                kpi(role, value, f"Sum of {field}", COLORS[list(info.roles).index(role)])
    measure = info.roles.get("Revenue") or info.roles.get("Profit") or (info.numeric[0] if info.numeric else None)
    if measure:
        section("Visual analysis", "Performance at a glance", "Interactive charts support zooming, hovering and exporting.")
        left, right = st.columns(2)
        with left:
            with st.container(border=True):
                if info.dates:
                    st.markdown(f"**{measure} over time**")
                    plot(trend_chart(frame, info.dates[0], measure), "overview_trend")
                else:
                    st.markdown(f"**Distribution of {measure}**")
                    plot(chart_style(px.histogram(frame, x=measure, color_discrete_sequence=COLORS)), "overview_dist")
        with right:
            with st.container(border=True):
                if info.categories:
                    st.markdown(f"**{measure} by {info.categories[0]}**")
                    plot(breakdown_chart(frame, info.categories[0], measure), "overview_breakdown")
                else:
                    st.markdown(f"**Distribution of {measure}**")
                    plot(chart_style(px.histogram(frame, x=measure, color_discrete_sequence=COLORS)), "overview_dist2")
    section("Calculated findings", "Business insights", "Automatically calculated from the current dataset.")
    findings = business_insights(frame, info)
    if findings:
        with st.container(border=True):
            for finding in findings:
                st.write("• " + finding)
    else:
        st.info("No recognized business metrics were found. Use Chart explorer to inspect your fields.")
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
                st.write(message["content"])
        question = st.chat_input("Ask a question about this dataset")
        if question:
            st.session_state.messages.append({"role": "user", "content": question})
            if consent:
                try:
                    answer = generate_ai(question, frame, info)
                except Exception:
                    answer = "Gemini could not respond. Calculated answer: " + local_answer(question, frame, info)
            else:
                answer = local_answer(question, frame, info)
            st.session_state.messages.append({"role": "assistant", "content": answer})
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
