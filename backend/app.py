"""Flask backend for the Real Estate Price Prediction System.

    python -m backend.app                  # http://localhost:5000
    gunicorn backend.app:app               # production (Render)

Endpoints
    GET  /locations      supported cities and areas (with listing counts and median price/sqft)
    POST /predict        {"city", "location", "sqft", "bedrooms", "bathrooms"} -> price in BDT
    GET  /health         status, model loaded or not
    GET  /model-info     metrics of Linear Regression, Decision Tree and Random Forest
    GET  /data-summary   data-collection and cleaning report
    GET  /test-results   latest automated test results (for the Testing page)
The website (frontend/*.html) is served from the same server, so no CORS setup is needed;
CORS headers are still sent so the frontend can also be hosted separately.

Sample-response mode: while the model is not trained yet (no model/price_model.joblib) or when
SAMPLE_MODE=1, /predict returns a clearly-labelled sample answer. This let the frontend team
build and connect the form before the ML team finished the model.
"""
from __future__ import annotations

import json
import math
import os
import time
import sqlite3
import uuid
from pathlib import Path

from flask import Flask, g, jsonify, request, send_from_directory

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
MODEL_PATH = Path(os.getenv("MODEL_PATH", ROOT / "model" / "price_model.joblib"))
META_PATH = ROOT / "model" / "model_meta.json"
CLEAN_REPORT = ROOT / "data" / "processed" / "cleaning_report.json"
TEST_RESULTS = ROOT / "reports" / "test_results.json"

DB_PATH = ROOT / "data" / "listings.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
UPLOAD_FOLDER = FRONTEND / "uploads"
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)

def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS user_listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                city TEXT NOT NULL,
                location TEXT NOT NULL,
                sqft REAL NOT NULL,
                bedrooms INTEGER NOT NULL,
                bathrooms INTEGER NOT NULL,
                asking_price REAL NOT NULL,
                seller_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                delete_pin TEXT NOT NULL DEFAULT '1234',
                role TEXT DEFAULT 'Owner',
                description TEXT,
                image_url TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        try:
            conn.execute("ALTER TABLE user_listings ADD COLUMN delete_pin TEXT NOT NULL DEFAULT '1234'")
        except sqlite3.OperationalError:
            pass

init_db()

# validation limits (also shown on the form)
LIMITS = {"sqft": (300, 10_000), "bedrooms": (1, 8), "bathrooms": (1, 8)}

app = Flask(__name__, static_folder=None)
app.json.ensure_ascii = False
app.json.sort_keys = False


# ------------------------------------------------------------------ model ---
class ModelStore:
    def __init__(self):
        self.pipeline = None
        self.meta = json.loads(META_PATH.read_text()) if META_PATH.exists() else {}
        self.sample_mode = os.getenv("SAMPLE_MODE", "0") == "1"
        if not self.sample_mode and os.getenv("AUTO_TRAIN", "1") == "1":
            self._train_if_needed()
        if not self.sample_mode and MODEL_PATH.exists():
            import joblib  # imported lazily so the sample mode works without scikit-learn

            self.pipeline = joblib.load(MODEL_PATH)
            reg = self.pipeline.named_steps["model"].regressor_
            if hasattr(reg, "n_jobs"):
                reg.n_jobs = 1  # one row at a time: threads only add overhead
            import pandas as pd

            self.pipeline.predict(pd.DataFrame([{"area": self.areas()[0]["area"] if self.areas() else "Mirpur",
                                                 "sqft": 1200, "bedrooms": 3, "bathrooms": 2}]))  # warm-up

    def _train_if_needed(self):
        """A model saved by another scikit-learn version may not load on this computer.
        In that case retrain it here with the saved best settings (about 10 seconds)."""
        try:
            import sys

            from ml import train

            ok, why = train.model_is_usable()
            if ok:
                return
            print(f"[model] {why} -> training with the saved best settings …", flush=True)
            argv, sys.argv = sys.argv, ["ml.train", "--fast"]
            try:
                train.main()
            finally:
                sys.argv = argv
            self.meta = json.loads(META_PATH.read_text())
        except Exception as e:  # noqa: BLE001 - never stop the server; fall back to sample mode
            print(f"[model] automatic training failed: {e}", flush=True)

    @property
    def ready(self) -> bool:
        return self.pipeline is not None

    def areas(self):
        return self.meta.get("locations") or SAMPLE_LOCATIONS

    def predict(self, area: str, sqft: float, bedrooms: int, bathrooms: int) -> float:
        import pandas as pd

        X = pd.DataFrame([{"area": area, "sqft": sqft, "bedrooms": bedrooms, "bathrooms": bathrooms}])
        return float(self.pipeline.predict(X)[0])


SAMPLE_LOCATIONS = [  # used only before the model exists
    {"city": "Dhaka", "area": a, "listings": 0, "median_price_per_sqft": p, "median_price_bdt": None}
    for a, p in [("Dhanmondi", 10000), ("Gulshan 2", 19000), ("Mirpur", 5500), ("Mohammadpur", 5600)]
]

store = ModelStore()


# ---------------------------------------------------------------- helpers ---
def bdt_group(n: float) -> str:
    """12345678 -> '1,23,45,678' (South-Asian grouping)."""
    s = str(int(round(n)))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts + [tail])


def bdt_words(n: float) -> str:
    if n >= 1e7:
        return f"{n / 1e7:.2f} crore"
    if n >= 1e5:
        return f"{n / 1e5:.1f} lakh"
    return f"{n:,.0f}"


def error(message: str, status: int = 400, fields: dict | None = None):
    body = {"ok": False, "error": message}
    if fields:
        body["fields"] = fields
    return jsonify(body), status


def _number(payload, name, errors, integer=False):
    raw = payload.get(name)
    label = {"sqft": "Size (sqft)", "bedrooms": "Bedrooms", "bathrooms": "Bathrooms"}[name]
    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        errors[name] = f"{label} is required."
        return None
    if isinstance(raw, bool):
        errors[name] = f"{label} must be a number."
        return None
    try:
        val = float(raw)
    except (TypeError, ValueError):
        errors[name] = f"{label} must be a number."
        return None
    if math.isnan(val) or math.isinf(val):
        errors[name] = f"{label} must be a number."
        return None
    if val <= 0:
        errors[name] = f"{label} must be greater than 0."
        return None
    if integer and not val.is_integer():
        errors[name] = f"{label} must be a whole number."
        return None
    lo, hi = LIMITS[name]
    if not lo <= val <= hi:
        errors[name] = f"{label} must be between {lo:,} and {hi:,}."
        return None
    return int(val) if integer else val


def validate(payload: dict):
    errors, clean = {}, {}
    city = str(payload.get("city") or "").strip()
    location = str(payload.get("location") or "").strip()
    cities = {a["city"].lower(): a["city"] for a in store.areas()}
    if not city:
        errors["city"] = "City is required."
    elif city.lower() not in cities:
        errors["city"] = f"City '{city}' is not supported. Supported: {', '.join(sorted(set(cities.values())))}."
    if not location:
        errors["location"] = "Location (area) is required."
    else:
        match = next((a for a in store.areas() if a["area"].lower() == location.lower()
                      and (not city or a["city"].lower() == city.lower())), None)
        if match is None:
            errors["location"] = (f"Location '{location}' is not supported. "
                                  "Choose an area from the list (GET /locations).")
        else:
            clean["location"], clean["city"] = match["area"], match["city"]
    clean["sqft"] = _number(payload, "sqft", errors)
    clean["bedrooms"] = _number(payload, "bedrooms", errors, integer=True)
    clean["bathrooms"] = _number(payload, "bathrooms", errors, integer=True)
    if not errors and clean["sqft"] / clean["bedrooms"] < 150:
        errors["sqft"] = "Size is too small for that many bedrooms (less than 150 sqft per bedroom)."
    return clean, errors


# --------------------------------------------------------------- hooks -----
@app.before_request
def _start_timer():
    g.t0 = time.perf_counter()


@app.after_request
def _headers(resp):
    resp.headers["X-Response-Time-ms"] = f"{(time.perf_counter() - g.t0) * 1000:.1f}"
    resp.headers["Access-Control-Allow-Origin"] = os.getenv("CORS_ORIGIN", "*")
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    resp.headers["Access-Control-Expose-Headers"] = "X-Response-Time-ms"
    return resp


# ------------------------------------------------------------------ API -----
@app.get("/locations")
def locations():
    areas = store.areas()
    return jsonify({
        "ok": True,
        "cities": sorted({a["city"] for a in areas}),
        "count": len(areas),
        "locations": [{"city": a["city"], "area": a["area"], "listings": a.get("listings"),
                       "median_price_per_sqft": a.get("median_price_per_sqft"),
                       "median_price_bdt": a.get("median_price_bdt")} for a in areas],
        "limits": {k: {"min": v[0], "max": v[1]} for k, v in LIMITS.items()},
    })


@app.route("/predict", methods=["GET", "POST", "OPTIONS"])
def predict():
    if request.method == "OPTIONS":
        return "", 204
    if request.method == "GET":
        return error("Use POST /predict with a JSON body.", 405)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error("Send a JSON body like {\"city\": \"Dhaka\", \"location\": \"Mirpur\", "
                     "\"sqft\": 1200, \"bedrooms\": 3, \"bathrooms\": 2}.", 400)
    data, errors = validate(payload)
    if errors:
        return error("Please fix the highlighted fields.", 422, errors)

    t0 = time.perf_counter()
    if store.ready:
        price, mode = store.predict(data["location"], data["sqft"], data["bedrooms"], data["bathrooms"]), "model"
    else:
        ppsf = next(a for a in store.areas() if a["area"] == data["location"])["median_price_per_sqft"] or 7000
        price, mode = ppsf * data["sqft"], "sample"
    price = round(price, -3)
    return jsonify({
        "ok": True,
        "mode": mode,
        "input": data,
        "estimated_price_bdt": price,
        "estimated_price_text": f"৳{bdt_group(price)} (≈ {bdt_words(price)} taka)",
        "price_per_sqft_bdt": round(price / data["sqft"]),
        "model": store.meta.get("best_model", "sample response") if mode == "model" else "sample response",
        "prediction_ms": round((time.perf_counter() - t0) * 1000, 1),
        "note": ("Statistical estimate based on current neighborhood market trends."
                 if mode == "model" else "SAMPLE RESPONSE - the trained model is not loaded yet."),
    })


@app.get("/health")
def health():
    return jsonify({"ok": True, "model_loaded": store.ready,
                    "mode": "model" if store.ready else "sample",
                    "model": store.meta.get("best_model")})


# -------------------------------------------------------- user listings ---
@app.get("/uploads/<path:filename>")
def serve_upload(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)


@app.route("/api/listings", methods=["GET", "POST"])
def handle_listings():
    if request.method == "GET":
        city = request.args.get("city", "").strip()
        location = request.args.get("location", "").strip()
        query = "SELECT id, title, city, location, sqft, bedrooms, bathrooms, asking_price, seller_name, phone, role, description, image_url, created_at FROM user_listings WHERE 1=1"
        params = []
        if city:
            query += " AND LOWER(city) = LOWER(?)"
            params.append(city)
        if location:
            query += " AND LOWER(location) LIKE LOWER(?)"
            params.append(f"%{location}%")
        query += " ORDER BY id DESC"

        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(query, params).fetchall()
            return jsonify({"ok": True, "listings": [dict(r) for r in rows]})

    data = request.form
    title = (data.get("title") or "").strip()
    city = (data.get("city") or "").strip()
    location = (data.get("location") or "").strip()
    seller_name = (data.get("seller_name") or "").strip()
    phone = (data.get("phone") or "").strip()
    delete_pin = (data.get("delete_pin") or "").strip()
    role = (data.get("role") or "Owner").strip()
    description = (data.get("description") or "").strip()

    try:
        sqft = float(data.get("sqft", 0))
        bedrooms = int(data.get("bedrooms", 0))
        bathrooms = int(data.get("bathrooms", 0))
        asking_price = float(data.get("asking_price", 0))
    except ValueError:
        return error("Invalid numeric values provided.")

    if not all([title, city, location, seller_name, phone, delete_pin]) or sqft <= 0 or asking_price <= 0:
        return error("Please fill in all required fields including the 4-digit Secret PIN.")

    if len(delete_pin) < 4:
        return error("Secret PIN must be at least 4 characters.")

    image_url = ""
    if "image" in request.files:
        file = request.files["image"]
        if file and file.filename:
            ext = Path(file.filename).suffix.lower()
            if ext in {".jpg", ".jpeg", ".png", ".webp"}:
                fname = f"{uuid.uuid4().hex}{ext}"
                file.save(UPLOAD_FOLDER / fname)
                image_url = f"uploads/{fname}"

    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute("""
            INSERT INTO user_listings 
            (title, city, location, sqft, bedrooms, bathrooms, asking_price, seller_name, phone, delete_pin, role, description, image_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (title, city, location, sqft, bedrooms, bathrooms, asking_price, seller_name, phone, delete_pin, role, description, image_url))
        new_id = cur.lastrowid

    return jsonify({"ok": True, "id": new_id, "message": "Property listed successfully!"}), 201


@app.delete("/api/listings/<int:listing_id>")
def delete_listing(listing_id):
    payload = request.get_json(silent=True) or {}
    pin = str(payload.get("pin") or "").strip()
    if not pin:
        return error("Secret PIN is required to delete this ad.", 400)

    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT delete_pin, image_url FROM user_listings WHERE id = ?", (listing_id,)).fetchone()
        if not row:
            return error("Listing not found.", 404)
        if row[0] != pin:
            return error("Incorrect Secret PIN! Only the creator can delete this ad.", 403)
        
        if row[1]:
            img_path = FRONTEND / row[1]
            if img_path.is_file():
                img_path.unlink(missing_ok=True)
                
        conn.execute("DELETE FROM user_listings WHERE id = ?", (listing_id,))
    return jsonify({"ok": True, "message": "Listing deleted successfully."})


# ------------------------------------------------------------- website -----
@app.get("/")
def index():
    return send_from_directory(FRONTEND, "index.html")


@app.get("/<path:path>")
def static_files(path):
    if (FRONTEND / path).is_file():
        return send_from_directory(FRONTEND, path)
    return send_from_directory(FRONTEND, "404.html"), 404


@app.errorhandler(405)
def _405(_):
    return error("Method not allowed.", 405)


@app.errorhandler(500)
def _500(_):
    return error("Internal server error.", 500)


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    print(f"Model loaded: {store.ready} ({store.meta.get('best_model', 'sample mode')})")
    print(f"Open http://localhost:{port}")
    app.run(host="0.0.0.0", port=port, debug=os.getenv("FLASK_DEBUG") == "1")
