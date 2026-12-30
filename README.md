# DATAWISE AI

DATAWISE AI is a Streamlit analytics workspace for CSV and Excel datasets. It profiles data with Pandas, builds interactive Plotly charts, calculates business insights and optionally uses Google Gemini for chat and recommendations.

## Features

- Sample sales workspace and CSV, XLSX or XLS upload with worksheet selection
- Row and column counts, missing cells and duplicate row counts
- Automatic detection of common revenue, profit and quantity columns
- Interactive trend, distribution, comparison and custom charts
- Calculated answers to common questions and optional Gemini conversations
- AI-generated recommendations and downloadable HTML reports with interactive charts
- Column profile CSV export
- Automatic chart selection, calculation evidence and data quality notes
- Optional group and date filters shared by insights, chat and reports
- Editable business metric mappings and an optional calculated sales formula

The included examples/sales.csv file can be used to try an upload.

## Run locally

Python 3.12 is recommended. Open a terminal in this project folder.

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m streamlit run app.py

On macOS or Linux, use .venv/bin/python in place of .\.venv\Scripts\python.exe. Open the local address printed by Streamlit. The sample dataset loads automatically.

### Beginner guide in Hinglish

1. Python install karke project folder mein terminal open karein.
2. Upar diye commands ek-ek karke run karein. Pehla command project ka alag Python environment banata hai. Doosra required packages install karta hai.
3. Streamlit ka local link browser mein open karein.
4. Sidebar se CSV ya Excel upload karein. Excel mein sheet select kar sakte hain.
5. Overview mein data health aur business metrics dekhein. Chart explorer mein fields choose karke graphs banayein.
6. AI studio mein questions poochhein. Basic calculated answers bina API key ke bhi milte hain.
7. Reports mein HTML report ya column profile download karein.

### Insights aur visuals ko verify karna

1. Overview mein Visual highlights automatically dataset ke hisaab se bante hain. Time series, group comparison, distribution aur relationship charts available fields par depend karte hain.
2. Business insights ki kisi finding ko kholkar uska calculation basis dekhein. Data quality and assumptions mein missing values, duplicates aur import notes milenge.
3. Analysis settings mein Revenue, Profit, Units aur primary date field confirm karein. Ambiguous dates ke liye correct format select kar sakte hain.
4. Filter dataset se group ya date range choose karein. Charts, chat aur report usi selected data par update honge.
5. Agar sales column nahi hai, Calculated sales mein price aur quantity select karein. Discount ka format source ke hisaab se choose karein. Formula sidebar mein dikhega.

Calculations observed values par based hain. Rows additive honi chahiye aur source ki completeness alag se confirm karni hogi. Calendar boundaries cover hone par bhi full data coverage prove nahi hoti. AI suggestions ki accuracy guaranteed nahi hai.

## Optional Gemini setup

Create a key in [Google AI Studio](https://aistudio.google.com/apikey). Keep the key out of source files and Git commits.

For local Streamlit setup, copy .streamlit/secrets.toml.example to .streamlit/secrets.toml and replace the example value with your key. The local secrets file is ignored by Git. Alternatively, set the GEMINI_API_KEY environment variable in the terminal that starts Streamlit. You can optionally set GEMINI_MODEL to a model available to your account. The default is gemini-3.5-flash-lite.

Gemini setup ke baad app restart karein. AI studio mein **Use Gemini for this session** select karne par questions, column names, numeric summaries, selected group labels and totals, and monthly totals are sent to Google. Raw dataset rows are not sent by the app. Review your data before enabling this option. API usage may incur charges. If the service is unavailable, calculated answers remain available.

Key ke liye example file ki copy banayein aur apni key us local copy mein daalein. Is file ko GitHub par upload na karein. Google ke saath data share karne se pehle AI studio ka notice padhein.

## Tests

    .\.venv\Scripts\python.exe -m pytest -q

Tests cover CSV and Excel loading, profiling, calculated answers, report generation and workspace navigation. The live Gemini service requires your own key and is not called by the automated tests.

Tests chalane se pata chalta hai ki sample files, calculations aur app ke pages expected tarah se kaam kar rahe hain.

## Deployment

After tests pass, push the project to GitHub. In Streamlit Community Cloud, create an app using this repository and app.py as the entry point. Add GEMINI_API_KEY to the app's Secrets settings if AI features are wanted. The app works without the key. Check your hosting plan's upload and memory limits for large files.

Cloud par publish karne ke liye repository aur app.py select karein. Gemini chahiye toh key hosting service ke Secrets section mein add karein.

## Project layout

    app.py                    Streamlit interface
    assets/style.css          Dashboard styling
    datawise/analysis.py      Loading, profiling, insights and charts
    datawise/assistant.py     Calculated chat and Gemini integration
    datawise/report.py        HTML report export
    datawise/sample.py        Repeatable sample dataset
    tests/                    Automated tests
    .streamlit/config.toml    App theme and upload size

Business metrics are detected from common column names. Totals use the values as provided and do not infer currency or units. Monthly comparisons use observed months, which may be incomplete. Verify conclusions against the original data.
