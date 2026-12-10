# BizMetrics — Business KPI and Statistics Calculator

A beginner-friendly Flask application for exploring sales CSV files. BizMetrics calculates business KPIs and descriptive statistics, draws interactive charts, and generates rule-based observations and suggestions grounded in the uploaded rows. It does not call a paid AI service.

## Project contents

- `app.py` — Flask routes, CSV validation, column recognition, calculations, and insights.
- `templates/` — Home, upload, dashboard, statistics, and insights pages.
- `static/css/style.css` — Responsive dashboard styling.
- `static/js/charts.js` — Chart.js visualizations.
- `sample_sales.csv` — 24 sample sales records.
- `requirements.txt` — Python packages.

## Run on Windows

1. Install Python 3.10 or newer from [python.org](https://www.python.org/downloads/). During setup, select **Add Python to PATH**.
2. Open PowerShell and move into the `BizMetrics` folder:

   ```powershell
   cd "C:\path\to\BizMetrics"
   ```

3. Create and activate a virtual environment:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   If PowerShell blocks activation for this terminal, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` and activate again.

4. Install the packages:

   ```powershell
   py -m pip install -r requirements.txt
   ```

5. Start the website:

   ```powershell
   py app.py
   ```

6. Open `http://127.0.0.1:5000` in your browser. Select **Upload data**, choose your CSV, then open the dashboard, statistics, and insights pages. Press **Ctrl+C** in PowerShell to stop the server.

## Deploy on Render

The repository includes a Render Blueprint in `render.yaml`. To publish the app, sign in to [Render](https://render.com), create a **Blueprint** from this GitHub repository, and approve the `bizmetrics` web service. Render installs the packages and deploys the app; the generated `BIZMETRICS_SECRET_KEY` protects Flask sessions. The free service may sleep when idle, and uploaded CSV files are temporary and can be removed when the service restarts or redeploys.

## CSV format

A sales amount column is required. The app recognizes common names such as `Total_Sales`, `Revenue`, `Sales`, `Amount`, `Order Total`, and `Total Revenue`. If no sales amount is present, it calculates `Quantity × Unit Price` when both columns exist. Product, category, order ID, and date columns are optional; including them enables more complete charts and KPIs. Column names can use spaces, underscores, or capitalization.

Rows with blank or non-numeric sales amounts are excluded and reported. Negative sales values are rejected. Dates that cannot be read are excluded from time charts while remaining in other calculations. The upload limit is 10 MB. When running locally, the app keeps the current upload under `instance/uploads/` for the active browser session. On Render, uploaded CSVs are sent to and stored temporarily on the app server and may be deleted when the service restarts or redeploys; avoid uploading sensitive data.

Chart.js and the optional Google Fonts are loaded from their public CDNs, so charts and those fonts need an internet connection; the Flask calculations run locally.
