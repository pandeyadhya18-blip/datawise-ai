"""Portable analysis tables and a paginated PDF summary."""

import io
import unicodedata
from xml.sax.saxutils import escape

import pandas as pd
import numpy as np
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.graphics.shapes import Drawing, Rect, String, Line
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

from .analysis import Profile, calculated_recommendations, quality_notes, verified_findings
from .metrics import (anomaly_notes, business_views, correlation_matrix, descriptive_statistics,
                      outlier_summary, quality_score)

METHODOLOGY = (
    "Quality score = 60% of cell completeness + 40% of unique-row share. "
    "This is a descriptive indicator, not a measure of factual accuracy. "
    "Totals sum non-missing values in confirmed additive fields and include repeated rows. "
    "Outliers use 1.5 times the interquartile range on fields with at least eight observations and positive IQR. "
    "Pearson correlations use at least five pairwise complete observations."
)


def analysis_tables(frame: pd.DataFrame, info: Profile) -> dict[str, pd.DataFrame]:
    score = quality_score(info)
    tables = {
        "Dataset quality": pd.DataFrame([{"Rows": info.rows, "Columns": info.columns, "Missing cells": info.missing,
                                          "Duplicate rows": info.duplicates, "Quality score": score.score,
                                          "Completeness %": score.completeness, "Uniqueness %": score.uniqueness}]),
        "Descriptive statistics": descriptive_statistics(frame, info),
        "Outlier flags": outlier_summary(frame, info),
    }
    if len(info.numeric) >= 2:
        matrix = correlation_matrix(frame, info)
        label = "Field"
        while label in matrix.columns:
            label += " (row)"
        tables["Pearson correlation"] = matrix.rename_axis(label).reset_index()
    for view in business_views(frame, info):
        tables[view.title] = view.table
    if info.roles:
        tables["Business KPIs"] = pd.DataFrame([
            {"Role": role, "Field": col, "Observed values": int(frame[col].count()),
             "Total": frame[col].sum(min_count=1)} for role, col in info.roles.items()
        ])
    return tables


def _plain(value, limit=None):
    text = str(value).replace("×", "x").replace("·", "-").replace("—", "-")
    normalized = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return normalized.encode("ascii", "replace").decode()[:limit]


def _pdf_chart(frame: pd.DataFrame, info: Profile):
    views = [v for v in business_views(frame, info) if v.title.endswith("performance")]
    labels, values, title = [], [], ""
    for view in views:
        table = view.table
        for column in table.columns[1:]:
            numeric = pd.to_numeric(table[column], errors="coerce")
            valid = table.loc[np.isfinite(numeric)].head(8)
            if not valid.empty:
                labels = valid.iloc[:, 0].astype(str).tolist()
                values = valid[column].astype(float).tolist()
                title = view.title + " - " + str(column)
                break
        if values:
            break
    if not values:
        labels = [str(c) for c in frame.columns[:8]]
        values = [int(frame[c].isna().sum()) for c in frame.columns[:8]]
        title = "Missing cells by field (first 8 fields)"
    if not values:
        return None
    drawing = Drawing(475, 36 + len(values) * 23)
    drawing.add(String(0, 22 + len(values) * 23, _plain(title, 65), fontSize=10, fillColor=colors.HexColor("#17334A")))
    low, high = min(0, min(values)), max(0, max(values))
    span = high - low or 1
    zero = 160 + (0 - low) / span * 210
    drawing.add(Line(zero, 8, zero, 14 + len(values) * 23, strokeColor=colors.HexColor("#CBD5E1")))
    for i, (label, value) in enumerate(zip(labels, values)):
        y = 13 + (len(values) - 1 - i) * 23
        end = 160 + (value - low) / span * 210
        drawing.add(String(0, y + 3, _plain(label, 24), fontSize=8, fillColor=colors.HexColor("#33465C")))
        drawing.add(Rect(min(zero, end), y, abs(end - zero), 12, fillColor=colors.HexColor("#087F8C"), strokeColor=None))
        drawing.add(String(378, y + 3, f"{value:,.2f}", fontSize=8, fillColor=colors.HexColor("#33465C")))
    return drawing


def build_pdf(frame: pd.DataFrame, info: Profile, name: str, recommendations: str = "") -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=42, leftMargin=42, topMargin=42, bottomMargin=42)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="DwTitle", parent=styles["Title"], textColor=colors.HexColor("#17334A"), alignment=0))
    styles.add(ParagraphStyle(name="DwBody", parent=styles["BodyText"], fontSize=10, leading=14, spaceAfter=6))
    story = []
    def paragraph(text, style="DwBody"):
        return Paragraph(escape(_plain(text)), styles[style])
    def heading(text):
        story.append(Paragraph(escape(_plain(text)), styles["Heading2"]))
    story.extend([paragraph("DATAWISE AI", "Heading3"), paragraph("Dataset analysis report", "DwTitle"),
                  paragraph(name), Spacer(1, 10)])
    score = quality_score(info)
    data = [["Rows", "Columns", "Missing cells", "Duplicate rows", "Quality score"],
            [f"{info.rows:,}", f"{info.columns:,}", f"{info.missing:,}", f"{info.duplicates:,}", f"{score.score:.1f}/100"]]
    table = Table(data, repeatRows=1, colWidths=[82, 75, 100, 105, 105], hAlign="LEFT")
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17334A")),
                               ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                               ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#EAF5F4")),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 8),
                               ("FONTSIZE", (0, 0), (-1, -1), 9)]))
    story.append(table)
    heading("Executive summary")
    findings = verified_findings(frame, info)
    story.extend(paragraph(f"{f.title}: {f.summary} {f.evidence}") for f in findings)
    if not findings:
        story.append(paragraph("No confirmed business metrics are available."))
    heading("Visual highlights")
    chart = _pdf_chart(frame, info)
    if chart:
        story.append(chart)
    heading("Issues and review items")
    notes = anomaly_notes(frame, info) + quality_notes(frame, info)
    story.extend(paragraph("- " + n) for n in notes[:30])
    if not notes:
        story.append(paragraph("No issues flagged by the available checks."))
    heading("Actionable suggestions")
    story.extend(paragraph("- " + n) for n in calculated_recommendations(frame, info))
    if recommendations:
        story.append(paragraph("AI interpretation (review against the findings): " + recommendations))
    heading("Calculation methodology")
    story.append(paragraph(METHODOLOGY))
    story.append(paragraph("Confirmed mappings: " + (", ".join(f"{k}: {v}" for k, v in info.roles.items()) or "None")))
    def footer(canvas, document):
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#52667E"))
        canvas.drawString(42, 24, "DATAWISE AI | Analytics report")
        canvas.drawRightString(A4[0] - 42, 24, f"Page {document.page}")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
