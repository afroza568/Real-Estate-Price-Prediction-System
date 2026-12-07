"""End-to-end test run that produces the evidence for the report.

    python -m tests.run_all

1. starts the real Flask server (model mode) and a second one in SAMPLE_MODE
2. API cases over real HTTP: valid, empty, negative, bad numbers, unsupported location/city,
   response time (100 requests, target < 2 s)
3. browser cases with Playwright: fills the prediction form on index.html (the first page) and checks
   that the price or the right error message appears; measures click-to-price time;
   saves screenshots to docs/evidence/
4. runs pytest (tests/test_api.py)
5. writes reports/test_results.json (shown on the Testing page) and prints a summary

Playwright is optional (pip install playwright && playwright install chromium).
Set CHROME_PATH to use an installed Chrome instead of Playwright's Chromium.
"""
from __future__ import annotations

import json
import os
import platform
import socket
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "evidence"
RESULTS = ROOT / "reports" / "test_results.json"
VALID = {"city": "Dhaka", "location": "Mirpur", "sqft": 1200, "bedrooms": 3, "bathrooms": 2}
cases: list[dict] = []


def record(name, layer, expected, actual, passed, ms=None):
    cases.append({"name": name, "layer": layer, "expected": expected, "actual": actual,
                  "passed": bool(passed), "ms": None if ms is None else round(ms)})
    print(f"  [{'PASS' if passed else 'FAIL'}] {layer:<8} {name}  ({actual})")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(sample: bool = False):
    port = free_port()
    env = {**os.environ, "PORT": str(port), "SAMPLE_MODE": "1" if sample else "0", "PYTHONUNBUFFERED": "1"}
    proc = subprocess.Popen([sys.executable, "-m", "backend.app"], cwd=ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            if requests.get(base + "/health", timeout=1).ok:
                return proc, base
        except requests.RequestException:
            time.sleep(0.5)
    proc.kill()
    raise RuntimeError("server did not start")


# -------------------------------------------------------------- API layer --
def api_cases(base: str):
    def post(body):
        t0 = time.perf_counter()
        r = requests.post(base + "/predict", json=body, timeout=10)
        return r, (time.perf_counter() - t0) * 1000

    t0 = time.perf_counter()
    r = requests.get(base + "/locations", timeout=10)
    ms = (time.perf_counter() - t0) * 1000
    n = r.json().get("count", 0)
    record("GET /locations returns supported areas", "API", "200 + list of areas", f"{r.status_code}, {n} areas",
           r.status_code == 200 and n > 0, ms)

    r, ms = post(VALID)
    d = r.json()
    record("Valid input (Mirpur, 1200 sqft, 3 bed, 2 bath)", "API", "200 + price in BDT",
           f"{r.status_code}, {d.get('estimated_price_text')}", r.status_code == 200 and d.get("estimated_price_bdt", 0) > 0, ms)

    r, ms = post({})
    record("Empty input {}", "API", "422 + message for all 5 fields",
           f"{r.status_code}, {len(r.json().get('fields', {}))} field errors",
           r.status_code == 422 and len(r.json().get("fields", {})) == 5, ms)

    r, ms = post({**VALID, "sqft": ""})
    record("Empty size", "API", "422 'Size (sqft) is required.'", f"{r.status_code}, {r.json().get('fields', {}).get('sqft')}",
           r.status_code == 422 and "required" in r.json()["fields"]["sqft"], ms)

    r, ms = post({**VALID, "sqft": -1200})
    record("Negative size (-1200)", "API", "422 'must be greater than 0'", f"{r.status_code}, {r.json().get('fields', {}).get('sqft')}",
           r.status_code == 422 and "greater than 0" in r.json()["fields"]["sqft"], ms)

    r, ms = post({**VALID, "bedrooms": -3})
    record("Negative bedrooms (-3)", "API", "422 'must be greater than 0'", f"{r.status_code}, {r.json().get('fields', {}).get('bedrooms')}",
           r.status_code == 422 and "greater than 0" in r.json()["fields"]["bedrooms"], ms)

    r, ms = post({**VALID, "bathrooms": 0})
    record("Zero bathrooms", "API", "422 'must be greater than 0'", f"{r.status_code}, {r.json().get('fields', {}).get('bathrooms')}",
           r.status_code == 422, ms)

    r, ms = post({**VALID, "sqft": "abc"})
    record("Text instead of a number", "API", "422 'must be a number'", f"{r.status_code}, {r.json().get('fields', {}).get('sqft')}",
           r.status_code == 422 and "number" in r.json()["fields"]["sqft"], ms)

    r, ms = post({**VALID, "location": "Atlantis"})
    record("Unsupported location 'Atlantis'", "API", "422 'not supported'", f"{r.status_code}, {r.json().get('fields', {}).get('location')}",
           r.status_code == 422 and "not supported" in r.json()["fields"]["location"], ms)

    r, ms = post({**VALID, "city": "Chattogram"})
    record("Unsupported city 'Chattogram'", "API", "422 'not supported'", f"{r.status_code}, {r.json().get('fields', {}).get('city')}",
           r.status_code == 422 and "not supported" in r.json()["fields"]["city"], ms)

    t0 = time.perf_counter()
    r = requests.post(base + "/predict", data="not json", headers={"Content-Type": "text/plain"}, timeout=10)
    record("Body is not JSON", "API", "400 + explanation", f"{r.status_code}", r.status_code == 400,
           (time.perf_counter() - t0) * 1000)

    # response time over many requests, different inputs
    import random
    rnd = random.Random(7)
    areas = [l["area"] for l in requests.get(base + "/locations").json()["locations"]]
    times = []
    for _ in range(100):
        body = {"city": "Dhaka", "location": rnd.choice(areas), "sqft": rnd.randint(600, 3000),
                "bedrooms": rnd.randint(2, 4), "bathrooms": rnd.randint(1, 4)}
        _, ms = post(body)
        times.append(ms)
    times.sort()
    p95 = times[94]
    record("Response time, 100 random valid requests", "API", "every request < 2,000 ms",
           f"median {statistics.median(times):.0f} ms, p95 {p95:.0f} ms, max {times[-1]:.0f} ms", times[-1] < 2000, p95)
    return {"api_requests": len(times), "api_median_ms": round(statistics.median(times)),
            "api_p95_ms": round(p95), "api_max_ms": round(times[-1])}


def sample_mode_case():
    proc, base = start_server(sample=True)
    try:
        t0 = time.perf_counter()
        r = requests.post(base + "/predict", json={**VALID, "location": "Dhanmondi"}, timeout=10)
        d = r.json()
        record("Sample-response mode (before the model existed)", "API", "200 + mode 'sample'",
               f"{r.status_code}, mode={d.get('mode')}", r.status_code == 200 and d.get("mode") == "sample",
               (time.perf_counter() - t0) * 1000)
    finally:
        proc.terminate()


# ------------------------------------------------------------ browser layer --
def ui_cases(base: str) -> dict:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("  (playwright not installed - browser tests skipped)")
        return {}
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    shots, ui_times = [], []
    with sync_playwright() as p:
        kw = {"executable_path": os.environ["CHROME_PATH"]} if os.getenv("CHROME_PATH") else {}
        browser = p.chromium.launch(**kw)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        console_errors = []
        page.on("pageerror", lambda e: console_errors.append(str(e)))

        def open_form():
            page.goto(base + "/index.html")
            page.wait_for_function("document.querySelector('#city').options.length > 1")

        def fill(area, sqft, bed, bath):
            page.fill("#location", area)
            page.keyboard.press("Escape")
            page.fill("#sqft", sqft)
            page.fill("#bedrooms", bed)
            page.fill("#bathrooms", bath)

        def shot(name, caption):
            path = EVIDENCE / f"{name}.png"
            page.screenshot(path=str(path), full_page=True)
            shots.append({"file": f"docs/evidence/{name}.png", "caption": caption})

        # 1. searchable dropdown
        open_form()
        page.click("#location")
        page.type("#location", "gul")
        n = page.locator("#location-list li[data-area]").count()
        names = page.locator("#location-list li[data-area]").all_inner_texts()
        shot("01_searchable_dropdown", "Typing 'gul' filters the area dropdown")
        record("Area dropdown is searchable", "Browser", "typing 'gul' shows only Gulshan areas",
               f"{n} matches: {', '.join(t.split()[0] + ' ' + t.split()[1] for t in names)}",
               n >= 1 and all("Gulshan" in t for t in names))

        # 2. valid input -> price
        page.click("#location-list li[data-area='Gulshan 1']")
        page.fill("#sqft", "2400"); page.fill("#bedrooms", "4"); page.fill("#bathrooms", "4")
        for i in range(5):  # click-to-price timing, measured in the browser
            t0 = time.perf_counter()
            page.click("#estimate-btn")
            page.wait_for_selector("#price-output")
            ui_times.append((time.perf_counter() - t0) * 1000)
            if i < 4:
                page.evaluate("document.querySelector('#result').innerHTML=''")
        price = page.inner_text("#price-output")
        shot("02_valid_estimate", "Valid input: the estimated price in BDT appears")
        record("Valid input shows the price", "Browser", "price in ৳ appears", f"{price}, click-to-price max {max(ui_times):.0f} ms",
               price.startswith("৳") and max(ui_times) < 2000, max(ui_times))

        # 3. empty form
        open_form()
        page.select_option("#city", "")
        page.click("#estimate-btn")
        msgs = page.locator(".field.invalid").count()
        err = page.inner_text("#error-message")
        shot("03_empty_input", "Empty form: every field shows an error")
        record("Empty form shows errors", "Browser", "5 field errors, no request sent", f"{msgs} fields marked, '{err.splitlines()[0]}'",
               msgs == 5)

        # 4. negative size
        open_form()
        fill("Mirpur", "-1200", "3", "2")
        page.click("#estimate-btn")
        m = page.inner_text("#f-sqft .msg")
        shot("04_negative_input", "Negative size: 'must be greater than 0'")
        record("Negative size shows an error", "Browser", "'Size (sqft) must be greater than 0.'", m, "greater than 0" in m)

        # 5. unsupported location
        open_form()
        fill("Atlantis", "1200", "3", "2")
        page.click("#estimate-btn")
        m = page.inner_text("#f-location .msg")
        shot("05_unsupported_location", "Unsupported location: clear error message")
        record("Unsupported location shows an error", "Browser", "'not a supported area'", m, "not a supported area" in m)

        # 6. server-side validation reaches the UI (client checks bypassed)
        open_form()
        res = page.evaluate("""async () => { const r = await api('/predict', {method:'POST', body: JSON.stringify({city:'Dhaka', location:'Mirpur', sqft:-5, bedrooms:3, bathrooms:2})});
                                              showError(r.data.error, r.data.fields, r.ms); return r.status; }""")
        m = page.inner_text("#error-message")
        shot("06_server_error_display", "Backend validation error shown by the frontend")
        record("Backend error message is displayed", "Browser", "422 from API shown in the page", f"{res}: {m.splitlines()[-1]}",
               res == 422 and "greater than 0" in m)

        # 7. every page loads without JavaScript errors
        bad = []
        for pg in ["index", "areas", "model", "data", "testing", "api", "about"]:
            page.goto(f"{base}/{pg}.html")
            page.wait_for_load_state("networkidle")
        if console_errors:
            bad = console_errors
        page.goto(base + "/areas.html"); page.wait_for_selector("#areas-table tbody tr td a")
        shot("07_areas_page", "Areas page: data from GET /locations")
        page.goto(base + "/model.html"); page.wait_for_selector("#model-table tbody tr")
        shot("08_model_page", "Model Results page: R² and MAE from GET /model-info")
        record("All 7 pages load without JavaScript errors", "Browser", "0 errors", f"{len(bad)} errors", not bad)
        browser.close()
    return {"ui_runs": len(ui_times), "ui_max_ms": round(max(ui_times)), "ui_median_ms": round(statistics.median(ui_times)),
            "screenshots": shots}


def run_pytest():
    t0 = time.perf_counter()
    out = subprocess.run([sys.executable, "-m", "pytest", "tests/test_api.py"], cwd=ROOT,
                         capture_output=True, text=True)
    last = (out.stdout.strip().splitlines() or ["no output"])[-1]
    record("pytest suite tests/test_api.py", "Unit", "all tests pass", last, out.returncode == 0,
           (time.perf_counter() - t0) * 1000)


def main():
    print("Starting server …")
    proc, base = start_server()
    try:
        print("API tests"); timing = api_cases(base)
        print("Sample-response mode"); sample_mode_case()
        print("Browser tests"); ui = ui_cases(base)
    finally:
        proc.terminate()
    print("pytest"); run_pytest()
    shots = ui.pop("screenshots", [])
    result = {"run_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
              "environment": f"{platform.system()} {platform.release()}, Python {platform.python_version()}",
              "timing": {**timing, **ui, "target_ms": 2000},
              "cases": cases, "screenshots": shots}
    RESULTS.parent.mkdir(exist_ok=True)
    RESULTS.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    passed = sum(c["passed"] for c in cases)
    print(f"\n{passed}/{len(cases)} passed -> {RESULTS.relative_to(ROOT)}")
    sys.exit(0 if passed == len(cases) else 1)


if __name__ == "__main__":
    main()
