from __future__ import annotations

import os
import re
import uuid
from pathlib import Path

import numpy as np
import pandas as pd
from flask import Flask, flash, redirect, render_template, request, send_from_directory, session, url_for
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "instance" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("BIZMETRICS_SECRET_KEY", "local-development-key-change-me"),
    MAX_CONTENT_LENGTH=MAX_UPLOAD_BYTES,
)

# Common spelling and naming variations are mapped to one consistent internal name.
ALIASES = {
    "order_id": {"orderid", "order", "invoiceid", "transactionid", "receiptid", "ordernumber"},
    "product": {"product", "productname", "item", "itemname", "sku", "producttitle"},
    "category": {"category", "productcategory", "department", "producttype"},
    "quantity": {"quantity", "qty", "units", "unitssold", "amountsold"},
    "unit_price": {"unitprice", "priceperunit", "price", "sellingprice"},
    "revenue": {"totalsales", "totalsale", "revenue", "sales", "salesamount", "totalrevenue", "amount", "total", "ordertotal"},
    "date": {"orderdate", "date", "saledate", "transactiondate", "purchasedate", "datetime"},
}


def normalized_name(value: object) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value).strip().lower())


def standardize_columns(frame: pd.DataFrame) -> pd.DataFrame:
    chosen: dict[str, str] = {}
    for column in frame.columns:
        key = normalized_name(column)
        for canonical, names in ALIASES.items():
            if key == normalized_name(canonical) or key in names:
                chosen.setdefault(canonical, column)
                break
    rename = {source: target for target, source in chosen.items()}
    return frame.rename(columns=rename)


def load_sales_data(path: Path) -> tuple[pd.DataFrame, list[str]]:
    try:
        raw = pd.read_csv(path)
    except (UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise ValueError("We couldn't read this CSV. Check that it is a valid, comma-separated file with a header row.") from exc
    if raw.empty or len(raw.columns) == 0:
        raise ValueError("This CSV has headers but no sales records. Add at least one row and try again.")
    frame = standardize_columns(raw)
    if "revenue" not in frame.columns:
        if {"quantity", "unit_price"}.issubset(frame.columns):
            frame["revenue"] = pd.to_numeric(frame["quantity"], errors="coerce") * pd.to_numeric(frame["unit_price"], errors="coerce")
        else:
            raise ValueError("A sales amount column is required. Include Revenue/Total Sales, or provide both Quantity and Unit Price.")
    frame["revenue"] = pd.to_numeric(frame["revenue"], errors="coerce")
    if "quantity" in frame.columns:
        frame["quantity"] = pd.to_numeric(frame["quantity"], errors="coerce")
    else:
        frame["quantity"] = np.nan
    if "product" not in frame.columns:
        frame["product"] = "Unspecified product"
    else:
        frame["product"] = frame["product"].fillna("").astype(str).str.strip().replace("", "Unspecified product")
    if "category" not in frame.columns:
        frame["category"] = "Unspecified category"
    else:
        frame["category"] = frame["category"].fillna("").astype(str).str.strip().replace("", "Unspecified category")
    if "order_id" not in frame.columns:
        frame["order_id"] = [f"Row {i + 1}" for i in range(len(frame))]
    else:
        frame["order_id"] = frame["order_id"].fillna("").astype(str).str.strip()
        blank = frame["order_id"].eq("")
        frame.loc[blank, "order_id"] = [f"Row {i + 1}" for i in np.flatnonzero(blank)]
    if "date" in frame.columns:
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    valid = frame["revenue"].notna() & np.isfinite(frame["revenue"])
    discarded = int((~valid).sum())
    frame = frame.loc[valid].copy()
    if frame.empty:
        raise ValueError("No usable sales amounts were found. Check that revenue values are numbers, or provide numeric Quantity and Unit Price columns.")
    if (frame["revenue"] < 0).any():
        raise ValueError("Sales amounts cannot be negative. Correct refunds or invalid values in the CSV and upload again.")
    notes = []
    if discarded:
        notes.append(f"{discarded} row(s) with blank or invalid sales amounts were excluded from calculations.")
    if "date" in frame.columns:
        bad_dates = int(frame["date"].isna().sum())
        if bad_dates:
            notes.append(f"{bad_dates} row(s) had dates that could not be read; those rows remain in other calculations.")
    return frame, notes


def current_data() -> tuple[pd.DataFrame | None, list[str]]:
    filename = session.get("upload_file")
    if not filename:
        return None, []
    path = UPLOAD_DIR / filename
    if not path.is_file():
        session.pop("upload_file", None)
        return None, []
    try:
        return load_sales_data(path)
    except ValueError:
        session.pop("upload_file", None)
        return None, []


def money(value: float) -> str:
    return f"${value:,.2f}"


def dashboard_data(frame: pd.DataFrame) -> dict:
    revenue = frame["revenue"].astype(float)
    order_revenue = frame.groupby("order_id")["revenue"].sum()
    product_totals = frame.groupby("product")["revenue"].sum().sort_values(ascending=False)
    category_revenue = frame.groupby("category")["revenue"].sum().sort_values(ascending=False)
    category_orders = frame.groupby("category")["order_id"].nunique().sort_values(ascending=False)
    dates_available = "date" in frame.columns and frame["date"].notna().any()
    trend_labels, trend_values = [], []
    if dates_available:
        dated = frame.dropna(subset=["date"]).assign(period=lambda d: d["date"].dt.strftime("%Y-%m-%d"))
        trend = dated.groupby("period")["revenue"].sum().sort_index()
        trend_labels, trend_values = trend.index.tolist(), [round(float(x), 2) for x in trend.tolist()]
    stats_series = revenue
    modes = stats_series.mode()
    stats = [
        ("Mean", float(stats_series.mean()), "The average sales amount per valid row."),
        ("Median", float(stats_series.median()), "The middle sales amount after sorting all rows."),
        ("Mode", float(modes.iloc[0]) if not modes.empty else None, "The most frequently occurring sales amount."),
        ("Minimum", float(stats_series.min()), "The smallest valid sales amount."),
        ("Maximum", float(stats_series.max()), "The largest valid sales amount."),
        ("Range", float(stats_series.max() - stats_series.min()), "The gap between the largest and smallest amount."),
        ("Standard deviation", float(stats_series.std(ddof=0)), "A typical distance from the average; larger means more variation."),
        ("Variance", float(stats_series.var(ddof=0)), "The squared spread around the average."),
        ("Total", float(stats_series.sum()), "The sum of all valid sales amounts."),
        ("Count", int(stats_series.count()), "The number of valid sales rows included."),
    ]
    total_quantity = float(frame["quantity"].sum()) if frame["quantity"].notna().any() else None
    top_product = str(product_totals.index[0]) if len(product_totals) else None
    top_product_value = float(product_totals.iloc[0]) if len(product_totals) else 0.0
    kpis = [
        ("Total revenue", money(float(revenue.sum())), "Sum of valid sales amounts."),
        ("Average sale", money(float(order_revenue.mean())), "Average revenue per unique order."),
        ("Total orders", f"{frame['order_id'].nunique():,}", "Unique order IDs in the uploaded data."),
        ("Minimum sale", money(float(revenue.min())), "Lowest valid sales amount."),
        ("Maximum sale", money(float(revenue.max())), "Highest valid sales amount."),
        ("Quantity sold", f"{total_quantity:,.0f}" if total_quantity is not None else "Not provided", "Sum of quantities when a quantity column exists."),
        ("Leading product", top_product or "Not available", f"Highest product revenue: {money(top_product_value)}."),
    ]
    charts = {
        "product": {"labels": product_totals.index.tolist(), "values": [round(float(x), 2) for x in product_totals.tolist()]},
        "categoryRevenue": {"labels": category_revenue.index.tolist(), "values": [round(float(x), 2) for x in category_revenue.tolist()]},
        "categoryOrders": {"labels": category_orders.index.tolist(), "values": [int(x) for x in category_orders.tolist()]},
        "trend": {"labels": trend_labels, "values": trend_values},
    }
    insights, suggestions = build_insights(frame, product_totals, category_revenue, revenue, dates_available)
    return {"kpis": kpis, "stats": stats, "charts": charts, "insights": insights, "suggestions": suggestions,
            "records": len(frame), "columns": len(frame.columns), "top_product": top_product,
            "revenue": float(revenue.sum()), "orders": int(frame["order_id"].nunique()), "notes": []}


def build_insights(frame: pd.DataFrame, products: pd.Series, categories: pd.Series, revenue: pd.Series, dates_available: bool) -> tuple[list[str], list[str]]:
    total = float(revenue.sum())
    mean = float(revenue.mean())
    std = float(revenue.std(ddof=0))
    insights = [f"The uploaded data contains {len(frame):,} valid sales row(s), with {frame['order_id'].nunique():,} unique order(s) and {money(total)} in recorded revenue."]
    if len(products):
        share = float(products.iloc[0] / total * 100) if total else 0
        insights.append(f"{products.index[0]} is the leading product by revenue at {money(float(products.iloc[0]))} ({share:.1f}% of recorded revenue).")
    if mean:
        cv = std / mean
        insights.append(f"Sales amounts have {'high' if cv >= 0.75 else 'moderate' if cv >= 0.35 else 'low'} variation in this dataset (standard deviation {money(std)} against an average of {money(mean)}).")
    if len(categories):
        share = float(categories.iloc[0] / total * 100) if total else 0
        insights.append(f"{categories.index[0]} is the largest revenue category, contributing {share:.1f}% of recorded revenue.")
    if dates_available:
        dated = frame.dropna(subset=["date"]).copy()
        daily = dated.groupby(dated["date"].dt.to_period("D"))["revenue"].sum()
        if len(daily) >= 2:
            change = float(daily.iloc[-1] - daily.iloc[0])
            direction = "increased" if change > 0 else "decreased" if change < 0 else "was unchanged"
            insights.append(f"Across the first and last dates with valid records, daily revenue {direction} by {money(abs(change))}. This compares endpoints and does not establish a long-term trend.")
        else:
            insights.append("A date column is present, but at least two distinct valid dates are needed to compare sales over time.")
    suggestions = []
    if len(products):
        suggestions.append(f"Review stock and customer feedback for {products.index[0]}, the highest-revenue product in this file, before making any expansion decision.")
    if len(categories) > 1:
        smallest = categories.index[-1]
        suggestions.append(f"Compare the products and pricing in {smallest} with the leading category; it has the lowest recorded category revenue in this file.")
    elif len(products) > 1:
        suggestions.append(f"Compare the lowest-revenue product ({products.index[-1]}) with the leading product to see whether pricing, availability, or promotion differs.")
    if dates_available:
        suggestions.append("Keep recording order dates consistently so you can compare matching periods and confirm whether the observed sales change persists.")
    else:
        suggestions.append("Include a consistent Order Date column in future exports to make time-based sales comparisons possible.")
    # Always provide three suggestions, while keeping each one tied to available data.
    if len(suggestions) < 3:
        suggestions.append(f"Track the average sale of {money(mean)} alongside total revenue in your next reporting period to see whether order values change.")
    return insights, suggestions[:3]


def render_analysis(template: str, active: str):
    frame, notes = current_data()
    if frame is None:
        if active != "upload":
            flash("Upload a sales CSV to see your business analysis.", "info")
        return redirect(url_for("upload"))
    data = dashboard_data(frame)
    data["notes"] = notes
    preview = frame.head(100).copy()
    preview = preview.astype(object).where(pd.notna(preview), "")
    return render_template(template, active=active, data=data, columns=preview.columns.tolist(), rows=preview.values.tolist(), source_name=session.get("source_name", "Uploaded CSV"))


@app.route("/")
def home():
    return render_template("index.html", active="home")


@app.route("/dashboard")
def dashboard():
    return render_analysis("dashboard.html", "dashboard")


@app.route("/upload", methods=["GET", "POST"])
def upload():
    if request.method == "POST":
        file = request.files.get("file")
        if not file or not file.filename:
            flash("Choose a CSV file before selecting Upload.", "error")
            return redirect(url_for("upload"))
        if Path(file.filename).suffix.lower() not in {".csv"}:
            flash("Please choose a .csv file. Excel files and other formats are not supported.", "error")
            return redirect(url_for("upload"))
        stored_name = f"{uuid.uuid4().hex}.csv"
        target = UPLOAD_DIR / secure_filename(stored_name)
        file.save(target)
        try:
            frame, notes = load_sales_data(target)
        except ValueError as exc:
            target.unlink(missing_ok=True)
            flash(str(exc), "error")
            return redirect(url_for("upload"))
        previous = session.get("upload_file")
        if previous and previous != stored_name:
            (UPLOAD_DIR / previous).unlink(missing_ok=True)
        session["upload_file"] = stored_name
        session["source_name"] = secure_filename(file.filename) or "Uploaded CSV"
        for note in notes:
            flash(note, "info")
        flash(f"Loaded {len(frame):,} valid sales row(s). Your dashboard is ready.", "success")
        return redirect(url_for("dashboard"))
    frame, notes = current_data()
    if frame is not None:
        preview = frame.head(100).astype(object).where(pd.notna(frame.head(100)), "")
        rows, columns = preview.values.tolist(), preview.columns.tolist()
    else:
        rows, columns = [], []
    return render_template("upload.html", active="upload", rows=rows, columns=columns, notes=notes,
                           record_count=len(frame) if frame is not None else 0,
                           column_count=len(frame.columns) if frame is not None else 0,
                           source_name=session.get("source_name", "Uploaded CSV"))


@app.route("/statistics")
def statistics():
    return render_analysis("statistics.html", "statistics")


@app.route("/insights")
def insights():
    return render_analysis("insights.html", "insights")


@app.route("/sample-data")
def sample_data():
    return send_from_directory(BASE_DIR, "sample_sales.csv", as_attachment=True, download_name="sample_sales.csv")


@app.errorhandler(413)
def too_large(_error):
    flash("This CSV is larger than the 10 MB upload limit. Save a smaller file and try again.", "error")
    return redirect(url_for("upload"))


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "0") == "1")
