# DATAWISE AI

DATAWISE AI is a Streamlit analytics workspace for CSV and Excel data. It combines Pandas and NumPy calculations, interactive Plotly charts, business analysis, a calculated question-and-answer assistant and optional Gemini interpretation.

## Workspace

- **Overview** shows record counts, missing cells, repeated rows, a quality indicator and confirmed business metrics. Charts adapt to the available fields.
- **Data profile** provides field types, descriptive statistics, missing values, duplicate counts, IQR outlier flags and Pearson correlations.
- **Business intelligence** compares available products, categories and regions, shows observed monthly performance, profitability and customer spend bands when the required fields exist.
- **Chart explorer** supports bar, line, area, pie, donut, histogram, scatter, box, heatmap and correlation views. Choose fields, grouping, aggregation and time periods where applicable. Shared dataset filters apply throughout the workspace.
- **AI studio** shows evidence-backed review cards and suggested actions. It calculates totals, grouped rankings, margins, period comparisons, associations and follow-ups. Common English and Hinglish questions are supported. Optional Gemini interpretation is shown separately from the calculation.
- **Reports** exports a structured HTML report, a paginated PDF summary, and CSV analysis tables.

## Run locally

Python 3.12 is recommended. Open a terminal in the project folder and run these commands in order on Windows.

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m streamlit run app.py

On macOS or Linux, use .venv/bin/python in place of .\.venv\Scripts\python.exe. Open the local address printed by Streamlit. The sample dataset loads automatically.

### Beginner guide

1. Pehle Python install karke project folder ka terminal open karein. Upar ke commands ek-ek karke run karein.
2. Browser mein Streamlit ka local link open karein. Sidebar se CSV, XLSX ya XLS upload karein. Excel mein worksheet choose kar sakte hain.
3. **Analysis settings** mein revenue, profit aur units ke fields ka meaning check karein. Confirm karein ki har row ka value jodna sahi hai. Sirf column ke naam se business totals activate nahi hote.
4. **Filter dataset** se date ya group select karein. Overview, charts, chat aur reports isi selection par kaam karte hain.
5. **AI studio** mein “What is total revenue?” ya “Which category has the highest profit?” poochhein. Supported questions API ke bina bhi calculate hote hain.
6. **Reports** se HTML, PDF ya analysis CSV download karein. Included examples/sales.csv se upload try kar sakte hain.

If there is no revenue field, **Calculated sales** can derive a field from selected price and quantity columns. Check the displayed formula and discount convention against the source before confirming the business mapping.

## Calculation notes

- Totals sum observed, non-missing values in confirmed additive fields. Repeated rows are included. Check the source for duplicate transactions and confirm units independently.
- The quality indicator is 60% cell completeness plus 40% unique-row share. It does not measure factual accuracy.
- Outlier flags use 1.5 times the interquartile range for fields with at least eight observations and a positive IQR. A flag is a review item.
- Pearson correlations require at least five paired observations and are undefined for constant fields. Correlation does not establish causation.
- Profitability uses summed profit divided by summed revenue on rows where both are present, when the revenue sum is positive.
- Monthly totals use observed dates. The app cannot establish whether a calendar period is complete.
- Customer spend bands use quartile cut points of observed total revenue per customer. Ties remain in the lower band.
- Pie and donut charts use sums or record counts. Scatter plots show a repeatable sample of at most 5,000 complete rows.
- Studio recommendations are review suggestions. Group changes and correlations do not establish causes. Period coverage may differ.

## Optional Gemini integration

Gemini requires a configured GEMINI_API_KEY. GEMINI_MODEL can select a model available to the account. The app works without Gemini and does not call the service unless the user enables it for the session. When enabled, questions, field names and calculated summaries or small result tables may be sent for interpretation. A bounded planning step can interpret otherwise unrecognized questions, with calculations performed locally. Usage may incur charges. A service failure leaves the calculated answer available.

The app labels model text as interpretation. Model output can still be inaccurate and should be checked against the calculated evidence. The live Gemini service has not been verified in this project environment.

## Tests

    .\.venv\Scripts\python.exe -m pytest -q

Tests cover CSV and XLSX loading, numeric and quality calculations, chart types, filtering, conversation follow-ups, report generation, provider mocks and Streamlit navigation. Legacy XLS loading is supported through xlrd but was not tested with a real XLS file. Large-file behavior depends on available memory and hosting limits.

PDF output simplifies text to Latin characters. Use HTML or CSV when original non-Latin text needs to be preserved.

## Deployment

For Streamlit Community Cloud, select this repository and app.py as the entry point. Gemini is optional. Check hosting upload and memory limits before using large datasets. Deployment to a hosted service is a separate step.

## Project layout

    app.py                    Streamlit workspace
    assets/style.css          Dashboard styling
    datawise/analysis.py      Loading, profiling and business findings
    datawise/metrics.py       Statistics, quality and business views
    datawise/charts.py        Validated chart queries
    datawise/query.py         Calculated questions and follow-up context
    datawise/insights.py      Evidence-backed observations and review actions
    datawise/language.py      Common Hinglish question phrasing
    datawise/assistant.py     Optional Gemini interpretation
    datawise/visuals.py       Automatic visual selection
    datawise/report.py        HTML reports
    datawise/exports.py       PDF reports and analysis tables
    datawise/sample.py        Repeatable sample dataset
    docs/FUNCTIONAL_AUDIT.md  Audit findings and verification scope
    docs/STUDIO_AUDIT.md      Studio findings and limitations
    tests/                    Automated tests
    .streamlit/config.toml    App theme and upload size
