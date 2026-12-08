"""Rebuild docs/FINAL_REPORT.md from the latest results.

    python -m tests.run_all       # produces reports/test_results.json + screenshots
    python -m tests.make_report   # writes docs/FINAL_REPORT.md
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO_URL = "https://claude.ai/artifact/EyQZnhq6Epgue2oxnXRceu (static build, model runs in the browser)"


def main():
    t = json.loads((ROOT / "reports/test_results.json").read_text())
    m = json.loads((ROOT / "model/model_meta.json").read_text())
    c = json.loads((ROOT / "data/processed/cleaning_report.json").read_text())
    best = next(r for r in m["models"] if r["model"] == m["best_model"])
    rows = "\n".join(f"| {i + 1} | {x['name']} | {x['layer']} | {x['expected']} | {x['actual']} | "
                     f"{str(x['ms']) + ' ms' if x['ms'] is not None else '—'} | {'PASS' if x['passed'] else 'FAIL'} |"
                     for i, x in enumerate(t["cases"]))
    shots = "\n\n".join(f"**Figure {i + 3}. {s['caption']}**\n\n![{s['caption']}](../{s['file']})"
                        for i, s in enumerate(t["screenshots"]))
    mrows = "\n".join(f"| {r['model']} | {r['test_r2']:.3f} | ৳{r['test_mae_bdt']:,.0f} | {r['test_mape']:.1%} | "
                      f"{r['cv_r2_mean']:.3f} ± {r['cv_r2_std']:.3f} | {r['train_r2']:.3f} |" for r in m["models"])
    steps = "\n".join(f"| {s['step']} | {s['removed'] or ''} | {s['remaining']:,} |" for s in c["steps"])
    tm, passed = t["timing"], sum(x["passed"] for x in t["cases"])
    doc = f"""# Final Report: Real Estate Price Prediction System

**Course:** SE331 Software Engineering Design Capstone · World University of Bangladesh · Batch 41, Section E1
**Team:** Afroza Yesmin (232-35-636), Taspia Ahmed (232-35-710), Sanzida Islam (232-35-701)
**Course teacher:** MD. Rashedul Alam
**Live demo:** {DEMO_URL} · **Code:** this repository

---

## 1. Problem and objective
Apartment prices in Bangladesh are set mostly by broker intuition. The project builds a web tool that estimates a fair price from four inputs (area, size, bedrooms, bathrooms), using a model trained on real listings. The proposal sets two targets: test R² ≥ 0.80, and a result shown within 2 seconds.

## 2. Work plan and roles
| Role | Responsibilities |
|---|---|
| A · Data & ML | scraping pbazaar.com, cleaning (notebook 01), training and comparing models (notebook 02), saving the `.joblib` |
| B · Web | Flask API (`GET /locations`, `POST /predict`), the 7-page frontend, integration, testing, deployment |

Both roles worked in parallel. Role B first built the form and API against the backend's **sample-response mode**, which returns a labelled sample price. When Role A delivered `model/price_model.joblib`, the API loaded it without any frontend change, and the whole flow was tested again (Section 7).

## 3. Data collection
* **Source:** https://pbazaar.com/en/apartment-for-sale
* **Tool:** Web Scraper Chrome extension (sitemap: `scraper/webscraper_sitemap.json`). A Python scraper with the same output is in `scraper/scrape_pbazaar.py`.
* **Date:** {c['collected_at_utc']} UTC (from the job timestamp in the export)
* **Raw data:** `data/raw/raw_data.xlsx`, {c['raw_rows']:,} listing cards in Dhaka (70 areas)
* **Fields:** property ID, area, city, category, size (sqft), sale price, bedrooms, bathrooms, parking, thumbnail
* **Privacy:** no advertiser names or phone numbers were collected.

## 4. Data cleaning
`notebooks/01_data_cleaning.ipynb` (same code as `python -m ml.cleaning`).

| Step | Removed | Rows left |
|---|---:|---:|
{steps}

Result: **{c['clean_rows']:,} rows, {c['areas']} areas**. Price skew is {c['price_skew_raw']:.2f} in BDT and {c['price_skew_log']:.2f} in log(BDT), so the models learn log price. Every removed row is kept with its reason in `data/processed/rejected_rows.csv`.

## 5. Model training and results
`notebooks/02_model_training.ipynb` (same code as `python -m ml.train`).
* Features: area (one-hot), sqft, bedrooms, bathrooms. Numbers are standardised; Linear Regression also uses log(sqft).
* 80/20 train/test split ({m['train_rows']} / {m['test_rows']} rows). Hyper-parameters were tuned by 5-fold grid search on the training split only.
* Selection rule: {m['selection_rule']}.

| Model | Test R² | Test MAE (BDT) | Test MAPE | 5-fold CV R² | Train R² |
|---|---:|---:|---:|---:|---:|
{mrows}

**Selected model: {m['best_model']}** (test R² {best['test_r2']:.3f}, test MAE ৳{best['test_mae_bdt'] / 1e5:.1f} lakh). The model and its preprocessing (one-hot encoder, scalers, log-target transform) are saved as **one** scikit-learn `Pipeline` in `model/price_model.joblib`, so the API cannot apply different preprocessing from training.

**Figure 1. Test R² and MAE of the three models**

![Model comparison](../reports/figures/model_comparison.png)

**Figure 2. Predicted vs. actual price (test set)**

![Predicted vs actual](../reports/figures/predicted_vs_actual.png)

**Discussion.** The Decision Tree overfits (train R² well above its test R²). The Random Forest averages many trees and generalises best. MAPE stays around 21–26% for every model, which is typical for asking-price data: two flats with the same area, size and rooms can differ a lot in finish, floor and age, and the form does not ask for those.

## 6. System design
* **Backend:** Flask (`backend/app.py`). `GET /locations` returns the supported areas. `POST /predict` validates the input, then runs the saved pipeline and returns `estimated_price_bdt`. It also serves the website.
* **Validation:** required fields; numbers > 0; size 300–10,000 sqft; bedrooms and bathrooms whole numbers from 1 to 8; supported city and area. Errors return HTTP 422 with a message per field.
* **Frontend:** 7 HTML pages (House Price Prediction as the first page, Areas, Model Results, Data Collection, Testing, API, About) with shared CSS/JS. The prediction page has a searchable area dropdown and shows the price or the error messages.
* **Deployment:** Render web service (`render.yaml`, gunicorn). The same server hosts the API and the pages.

## 7. Testing and evidence
Command: `python -m tests.run_all` (real Flask server + Playwright browser), run {t['run_at_utc']} UTC on {t['environment']}.

**Result: {passed} / {len(t['cases'])} test cases passed.**

| Metric | Value | Target |
|---|---:|---:|
| API response time, {tm['api_requests']} random valid requests | median {tm['api_median_ms']} ms · p95 {tm['api_p95_ms']} ms · max {tm['api_max_ms']} ms | < 2,000 ms |
| Browser click → price shown ({tm['ui_runs']} runs) | median {tm['ui_median_ms']} ms · max {tm['ui_max_ms']} ms | < 2,000 ms |

| # | Test | Layer | Expected | Actual | Time | Result |
|---|---|---|---|---|---:|---|
{rows}

### Screenshots

{shots}

## 8. Conclusion
The system meets the proposal's main targets. The best model reaches test R² {best['test_r2']:.3f} (target ≥ 0.80), and a price appears in the browser in {tm['ui_max_ms']} ms or less (target < 2 s). Invalid input (empty, negative, non-numeric, unsupported area or city) gets a clear message instead of a wrong price.

**Limitations and future work:** asking prices are not sale prices; only {c['areas']} Dhaka areas have enough data; adding floor level, building age and condition (from detail pages or photos) and collecting data over time would improve accuracy and allow price trends.
"""
    (ROOT / "docs/FINAL_REPORT.md").write_text(doc, encoding="utf-8")
    print("wrote docs/FINAL_REPORT.md")


if __name__ == "__main__":
    main()
