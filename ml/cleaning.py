"""Data cleaning for the team-scraped pbazaar.com listings.

Input : data/raw/raw_data.xlsx  (Web Scraper Chrome-extension export, sheet "Sheet1")
Output: data/processed/clean_data.csv          rows used for modelling
        data/processed/rejected_rows.csv       every removed row + the reason
        data/processed/cleaning_report.json    counts per step

Run:  python -m ml.cleaning
The notebook notebooks/01_data_cleaning.ipynb runs the same functions step by step.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "raw_data.xlsx"
OUT_DIR = ROOT / "data" / "processed"

# ---- rules (documented in README / report) -------------------------------
MIN_SQFT, MAX_SQFT = 300, 10_000          # flats outside this are typos or not apartments
MIN_PPSF, MAX_PPSF = 2_000, 60_000         # BDT per sqft sanity range for Bangladesh
MAX_ROOMS = 8                              # 10 bedrooms / -3 bedrooms are entry errors
TOTAL_PRICE_THRESHOLD = 150_000            # a "per sqft" value above this is a total price
IQR_K = 1.5                                # Tukey fence on log(price per sqft) per area
MIN_GROUP_FOR_IQR = 8
MIN_LISTINGS_PER_AREA = 5                  # areas with fewer rows are "unsupported"


def _num(text):
    """'10,000.00৳ /sft' -> 10000.0 ; 'Negotiable' -> NaN."""
    if text is None or (isinstance(text, float) and np.isnan(text)):
        return np.nan
    m = re.search(r"-?[\d,]+(?:\.\d+)?", str(text))
    return float(m.group(0).replace(",", "")) if m else np.nan


def _tidy(property_id, category, location, size, price, beds, baths, parking, image, page) -> pd.DataFrame:
    loc = location.astype(str).str.replace("Location:", "", regex=False)
    return pd.DataFrame({
        "property_id": property_id.map(_num).astype("Int64"),
        "property_type": category.astype(str).str.strip(),
        "area": loc.str.split(",").str[0].str.strip(),
        "city": loc.str.split(",").str[-1].str.strip(),
        "sqft": size.map(_num),
        "price_text": price.astype(str).str.strip(),
        "bedrooms": beds.map(_num),
        "bathrooms": baths.map(_num),
        "parking": parking.map(lambda s: 0.0 if str(s).startswith("No") else _num(s)),
        "image_url": image,
        "source_page": page,
    })


def parse_raw(path: Path | str = RAW) -> pd.DataFrame:
    """Turn a raw scrape into tidy typed columns (no rows removed).

    Accepts the Web Scraper extension export (.xlsx, sheet "Sheet1") or the CSV written by
    scraper/scrape_pbazaar.py.
    """
    path = Path(path)
    if path.suffix.lower() == ".csv":
        raw = pd.read_csv(path, dtype=str)
        df = _tidy(raw["property_id"], raw["category"], raw["location"], raw["size"], raw["price"],
                   raw["bedrooms"], raw["bathrooms"], raw["parking"], raw["image_url"], raw["source_page"])
        df["scraped_at_utc"] = raw["scraped_at_utc"]
    else:
        raw = pd.read_excel(path, sheet_name="Sheet1")
        df = _tidy(raw["data8"], raw["category"], raw["data7"].fillna(raw["data2"]), raw["data9"], raw["data10"],
                   raw["data11"], raw["data12"], raw["data13"], raw["image"], raw["web_scraper_start_url"])
        # web_scraper_order = "<unix time of the scraping job>-<row>"
        ts = raw["web_scraper_order"].str.split("-").str[0].astype(int)
        df["scraped_at_utc"] = pd.to_datetime(ts, unit="s", utc=True).dt.strftime("%Y-%m-%d %H:%M:%S")

    # price: pbazaar labels every price "৳ /sft", but some sellers type the TOTAL price there
    value = df["price_text"].map(_num)
    per_sqft_label = df["price_text"].str.contains("/sft", regex=False)
    is_total = (~per_sqft_label) | (value >= TOTAL_PRICE_THRESHOLD)
    df["price_per_sqft"] = np.where(is_total, value / df["sqft"], value)
    df["price_bdt"] = np.where(is_total, value, value * df["sqft"])
    df["price_interpretation"] = np.where(value.isna(), "missing",
                                          np.where(is_total, "total_price", "per_sqft"))
    return df


def _drop(df, mask, reason, log, rejected):
    mask = mask.fillna(False)
    if mask.any():
        r = df[mask].copy()
        r["reject_reason"] = reason
        rejected.append(r)
    log.append({"step": reason, "removed": int(mask.sum()), "remaining": int((~mask).sum())})
    return df[~mask]


def iqr_outliers(values: pd.Series, k: float = IQR_K) -> pd.Series:
    q1, q3 = values.quantile([0.25, 0.75])
    iqr = q3 - q1
    return (values < q1 - k * iqr) | (values > q3 + k * iqr)


def clean(df: pd.DataFrame):
    log, rejected = [{"step": "raw rows", "removed": 0, "remaining": len(df)}], []
    df = _drop(df, df["price_bdt"].isna(), "price is 'Negotiable' / missing", log, rejected)
    df = _drop(df, df["property_type"].ne("Apartment") & df["property_type"].ne("Residential Apartment"),
               "not an apartment (independent house)", log, rejected)
    df = _drop(df, df[["sqft", "bedrooms", "bathrooms"]].isna().any(axis=1), "missing size / rooms", log, rejected)
    df = _drop(df, ~df["sqft"].between(MIN_SQFT, MAX_SQFT), f"size outside {MIN_SQFT}-{MAX_SQFT} sqft", log, rejected)
    df = _drop(df, ~df["bedrooms"].between(1, MAX_ROOMS) | ~df["bathrooms"].between(1, MAX_ROOMS),
               f"bedrooms/bathrooms outside 1-{MAX_ROOMS}", log, rejected)
    df = _drop(df, ~df["price_per_sqft"].between(MIN_PPSF, MAX_PPSF),
               f"price per sqft outside {MIN_PPSF:,}-{MAX_PPSF:,} BDT", log, rejected)
    df = _drop(df, df.duplicated(["area", "sqft", "bedrooms", "bathrooms", "price_bdt"], keep="first"),
               "duplicate listing (same area, size, rooms, price)", log, rejected)

    # IQR outliers of log(price per sqft) inside each area (small areas use the city-wide fence)
    lp = np.log(df["price_per_sqft"])
    sizes = df["area"].map(df["area"].value_counts())
    out = pd.Series(False, index=df.index)
    for _, idx in df[sizes >= MIN_GROUP_FOR_IQR].groupby("area").groups.items():
        out.loc[idx] = iqr_outliers(lp.loc[idx])
    small = sizes < MIN_GROUP_FOR_IQR
    q1, q3 = lp.quantile([0.25, 0.75])
    out.loc[small] = (lp[small] < q1 - IQR_K * (q3 - q1)) | (lp[small] > q3 + IQR_K * (q3 - q1))
    df = _drop(df, out, "outlier price per sqft (IQR within area)", log, rejected)

    counts = df["area"].value_counts()
    df = _drop(df, df["area"].map(counts) < MIN_LISTINGS_PER_AREA,
               f"area has fewer than {MIN_LISTINGS_PER_AREA} listings (unsupported)", log, rejected)

    df = df.astype({"bedrooms": int, "bathrooms": int, "sqft": int})
    df["price_bdt"] = df["price_bdt"].round(0)
    df["price_per_sqft"] = df["price_per_sqft"].round(0)
    rej = pd.concat(rejected, ignore_index=True) if rejected else pd.DataFrame()
    return df.reset_index(drop=True), rej, log


def main():
    import argparse

    ap = argparse.ArgumentParser(description="Clean the scraped listings")
    ap.add_argument("--input", type=Path, default=RAW, help="raw .xlsx (Web Scraper) or .csv (Python scraper)")
    args = ap.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    parsed = parse_raw(args.input)
    clean_df, rejected, log = clean(parsed)
    cols = ["property_id", "area", "city", "sqft", "bedrooms", "bathrooms", "parking",
            "price_per_sqft", "price_bdt", "source_page", "scraped_at_utc"]
    clean_df[cols].to_csv(OUT_DIR / "clean_data.csv", index=False)
    rejected.to_csv(OUT_DIR / "rejected_rows.csv", index=False)
    report = {
        "source": "https://pbazaar.com/en/apartment-for-sale",
        "input_file": str(Path(args.input).relative_to(ROOT)) if Path(args.input).is_absolute() else str(args.input),
        "collected_at_utc": parsed["scraped_at_utc"].min(),
        "raw_rows": len(parsed),
        "clean_rows": len(clean_df),
        "areas": int(clean_df["area"].nunique()),
        "cities": sorted(clean_df["city"].unique().tolist()),
        "steps": log,
        "price_skew_raw": float(clean_df["price_bdt"].skew()),
        "price_skew_log": float(np.log(clean_df["price_bdt"]).skew()),
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
    }
    (OUT_DIR / "cleaning_report.json").write_text(json.dumps(report, indent=2))
    for s in log:
        print(f"{s['step']:<55} -{s['removed']:>4}  -> {s['remaining']}")
    print(f"\nClean dataset: {len(clean_df)} rows, {report['areas']} areas -> data/processed/clean_data.csv")


if __name__ == "__main__":
    main()
