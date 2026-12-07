# Final Report: Real Estate Price Prediction System

**Course:** SE331 Software Engineering Design Capstone · World University of Bangladesh · Batch 41, Section E1
**Team:** Afroza Yesmin (232-35-636), Taspia Ahmed (232-35-710), Sanzida Islam (232-35-701)
**Course teacher:** MD. Rashedul Alam
**Live demo:** https://claude.ai/artifact/EyQZnhq6Epgue2oxnXRceu (static build, model runs in the browser) · **Code:** this repository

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
* **Date:** 2026-12-02 18:14:34 UTC (from the job timestamp in the export)
* **Raw data:** `data/raw/raw_data.xlsx`, 2,211 listing cards in Dhaka (70 areas)
* **Fields:** property ID, area, city, category, size (sqft), sale price, bedrooms, bathrooms, parking, thumbnail
* **Privacy:** no advertiser names or phone numbers were collected.

## 4. Data cleaning
`notebooks/01_data_cleaning.ipynb` (same code as `python -m ml.cleaning`).

| Step | Removed | Rows left |
|---|---:|---:|
| raw rows |  | 2,211 |
| price is 'Negotiable' / missing | 179 | 2,032 |
| not an apartment (independent house) | 2 | 2,030 |
| missing size / rooms |  | 2,030 |
| size outside 300-10000 sqft | 20 | 2,010 |
| bedrooms/bathrooms outside 1-8 | 3 | 2,007 |
| price per sqft outside 2,000-60,000 BDT | 19 | 1,988 |
| duplicate listing (same area, size, rooms, price) | 78 | 1,910 |
| outlier price per sqft (IQR within area) | 52 | 1,858 |
| area has fewer than 5 listings (unsupported) | 49 | 1,809 |

Result: **1,809 rows, 46 areas**. Price skew is 3.53 in BDT and 0.81 in log(BDT), so the models learn log price. Every removed row is kept with its reason in `data/processed/rejected_rows.csv`.

## 5. Model training and results
`notebooks/02_model_training.ipynb` (same code as `python -m ml.train`).
* Features: area (one-hot), sqft, bedrooms, bathrooms. Numbers are standardised; Linear Regression also uses log(sqft).
* 80/20 train/test split (1447 / 362 rows). Hyper-parameters were tuned by 5-fold grid search on the training split only.
* Selection rule: highest 5-fold cross-validated R² on the training split.

| Model | Test R² | Test MAE (BDT) | Test MAPE | 5-fold CV R² | Train R² |
|---|---:|---:|---:|---:|---:|
| Linear Regression | 0.791 | ৳3,204,338 | 21.5% | 0.830 ± 0.033 | 0.845 |
| Decision Tree | 0.778 | ৳3,691,464 | 25.7% | 0.805 ± 0.044 | 0.886 |
| Random Forest | 0.843 | ৳3,185,107 | 23.4% | 0.848 ± 0.022 | 0.954 |

**Selected model: Random Forest** (test R² 0.843, test MAE ৳31.9 lakh). The model and its preprocessing (one-hot encoder, scalers, log-target transform) are saved as **one** scikit-learn `Pipeline` in `model/price_model.joblib`, so the API cannot apply different preprocessing from training.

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
Command: `python -m tests.run_all` (real Flask server + Playwright browser), run 2026-12-06 06:11:41 UTC on Linux 6.18.44-fc-v1252, Python 3.13.18.

**Result: 21 / 21 test cases passed.**

| Metric | Value | Target |
|---|---:|---:|
| API response time, 100 random valid requests | median 22 ms · p95 27 ms · max 30 ms | < 2,000 ms |
| Browser click → price shown (5 runs) | median 76 ms · max 108 ms | < 2,000 ms |

| # | Test | Layer | Expected | Actual | Time | Result |
|---|---|---|---|---|---:|---|
| 1 | GET /locations returns supported areas | API | 200 + list of areas | 200, 46 areas | 2 ms | PASS |
| 2 | Valid input (Mirpur, 1200 sqft, 3 bed, 2 bath) | API | 200 + price in BDT | 200, ৳63,21,000 (≈ 63.2 lakh taka) | 29 ms | PASS |
| 3 | Empty input {} | API | 422 + message for all 5 fields | 422, 5 field errors | 2 ms | PASS |
| 4 | Empty size | API | 422 'Size (sqft) is required.' | 422, Size (sqft) is required. | 2 ms | PASS |
| 5 | Negative size (-1200) | API | 422 'must be greater than 0' | 422, Size (sqft) must be greater than 0. | 2 ms | PASS |
| 6 | Negative bedrooms (-3) | API | 422 'must be greater than 0' | 422, Bedrooms must be greater than 0. | 2 ms | PASS |
| 7 | Zero bathrooms | API | 422 'must be greater than 0' | 422, Bathrooms must be greater than 0. | 2 ms | PASS |
| 8 | Text instead of a number | API | 422 'must be a number' | 422, Size (sqft) must be a number. | 2 ms | PASS |
| 9 | Unsupported location 'Atlantis' | API | 422 'not supported' | 422, Location 'Atlantis' is not supported. Choose an area from the list (GET /locations). | 2 ms | PASS |
| 10 | Unsupported city 'Chattogram' | API | 422 'not supported' | 422, City 'Chattogram' is not supported. Supported: Dhaka. | 2 ms | PASS |
| 11 | Body is not JSON | API | 400 + explanation | 400 | 2 ms | PASS |
| 12 | Response time, 100 random valid requests | API | every request < 2,000 ms | median 22 ms, p95 27 ms, max 30 ms | 27 ms | PASS |
| 13 | Sample-response mode (before the model existed) | API | 200 + mode 'sample' | 200, mode=sample | 3 ms | PASS |
| 14 | Area dropdown is searchable | Browser | typing 'gul' shows only Gulshan areas | 2 matches: Gulshan 1, Gulshan 2 | — | PASS |
| 15 | Valid input shows the price | Browser | price in ৳ appears | ৳3,01,89,000, click-to-price max 108 ms | 108 ms | PASS |
| 16 | Empty form shows errors | Browser | 5 field errors, no request sent | 5 fields marked, 'Please fix the highlighted fields.' | — | PASS |
| 17 | Negative size shows an error | Browser | 'Size (sqft) must be greater than 0.' | Size (sqft) must be greater than 0. | — | PASS |
| 18 | Unsupported location shows an error | Browser | 'not a supported area' | “Atlantis” is not a supported area. Pick one from the list. | — | PASS |
| 19 | Backend error message is displayed | Browser | 422 from API shown in the page | 422: Size (sqft) must be greater than 0. | — | PASS |
| 20 | All 7 pages load without JavaScript errors | Browser | 0 errors | 0 errors | — | PASS |
| 21 | pytest suite tests/test_api.py | Unit | all tests pass | 22 passed in 2.00s | 2662 ms | PASS |

### Screenshots

**Figure 3. Typing 'gul' filters the area dropdown**

![Typing 'gul' filters the area dropdown](../docs/evidence/01_searchable_dropdown.png)

**Figure 4. Valid input: the estimated price in BDT appears**

![Valid input: the estimated price in BDT appears](../docs/evidence/02_valid_estimate.png)

**Figure 5. Empty form: every field shows an error**

![Empty form: every field shows an error](../docs/evidence/03_empty_input.png)

**Figure 6. Negative size: 'must be greater than 0'**

![Negative size: 'must be greater than 0'](../docs/evidence/04_negative_input.png)

**Figure 7. Unsupported location: clear error message**

![Unsupported location: clear error message](../docs/evidence/05_unsupported_location.png)

**Figure 8. Backend validation error shown by the frontend**

![Backend validation error shown by the frontend](../docs/evidence/06_server_error_display.png)

**Figure 9. Areas page: data from GET /locations**

![Areas page: data from GET /locations](../docs/evidence/07_areas_page.png)

**Figure 10. Model Results page: R² and MAE from GET /model-info**

![Model Results page: R² and MAE from GET /model-info](../docs/evidence/08_model_page.png)

## 8. Conclusion
The system meets the proposal's main targets. The best model reaches test R² 0.843 (target ≥ 0.80), and a price appears in the browser in 108 ms or less (target < 2 s). Invalid input (empty, negative, non-numeric, unsupported area or city) gets a clear message instead of a wrong price.

**Limitations and future work:** asking prices are not sale prices; only 46 Dhaka areas have enough data; adding floor level, building age and condition (from detail pages or photos) and collecting data over time would improve accuracy and allow price trends.
