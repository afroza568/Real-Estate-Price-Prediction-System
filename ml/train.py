"""Train and compare Linear Regression, Decision Tree and Random Forest.

    python -m ml.train

* Features : area (location), sqft, bedrooms, bathrooms   (exactly the website form)
* Target   : price in BDT. Models learn log(price) because prices are right-skewed;
             predictions are converted back to BDT (TransformedTargetRegressor).
* Split    : 80 % train / 20 % test (random_state=42). Hyper-parameters are tuned with
             5-fold cross-validation on the TRAIN split only; the test split is used once.
* Selection: the model with the best 5-fold CV R² on the training split.
* Output   : model/price_model.joblib  -> one sklearn Pipeline = preprocessing + best model
             model/model_meta.json      -> metrics of all models, supported areas, ranges
             reports/model_comparison.csv, reports/figures/*.png
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error, r2_score
from sklearn.model_selection import GridSearchCV, KFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeRegressor

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed" / "clean_data.csv"
MODEL_DIR = ROOT / "model"
REPORTS = ROOT / "reports"
FEATURES = ["area", "sqft", "bedrooms", "bathrooms"]
TARGET = "price_bdt"
SEED = 42


def make_preprocessor(log_sqft: bool) -> ColumnTransformer:
    """Same preprocessing for every model: one-hot area + scaled numbers."""
    num_steps = ([("log", FunctionTransformer(np.log1p, feature_names_out="one-to-one"))] if log_sqft else []) \
        + [("scale", StandardScaler())]
    return ColumnTransformer([
        ("area", OneHotEncoder(handle_unknown="ignore"), ["area"]),
        ("sqft", Pipeline(num_steps), ["sqft"]),
        ("rooms", StandardScaler(), ["bedrooms", "bathrooms"]),
    ])


def make_pipeline(model, log_sqft: bool) -> Pipeline:
    reg = TransformedTargetRegressor(regressor=model, func=np.log, inverse_func=np.exp)
    return Pipeline([("preprocess", make_preprocessor(log_sqft)), ("model", reg)])


CANDIDATES = {
    "Linear Regression": (make_pipeline(LinearRegression(), log_sqft=True), {}),
    "Decision Tree": (make_pipeline(DecisionTreeRegressor(random_state=SEED), log_sqft=False),
                      {"model__regressor__max_depth": [4, 6, 8, 10, 12, None],
                       "model__regressor__min_samples_leaf": [1, 3, 5, 10]}),
    "Random Forest": (make_pipeline(RandomForestRegressor(random_state=SEED, n_jobs=-1), log_sqft=False),
                      {"model__regressor__n_estimators": [200, 400],
                       "model__regressor__max_depth": [None, 12, 20],
                       "model__regressor__min_samples_leaf": [1, 2, 4],
                       "model__regressor__max_features": [0.5, 1.0]}),
}


# Best settings found by the full grid search. --fast trains these directly (seconds instead of
# minutes), so a fresh computer gives exactly the same model as the full run.
FAST_PARAMS = {
    "Linear Regression": {},
    "Decision Tree": {"model__regressor__max_depth": 8, "model__regressor__min_samples_leaf": 5},
    "Random Forest": {"model__regressor__n_estimators": 200, "model__regressor__max_depth": 12,
                      "model__regressor__min_samples_leaf": 1, "model__regressor__max_features": 0.5},
}


def model_is_usable() -> tuple[bool, str]:
    """True if model/price_model.joblib exists, matches this scikit-learn and can predict."""
    path, meta = MODEL_DIR / "price_model.joblib", MODEL_DIR / "model_meta.json"
    if not path.exists() or not meta.exists():
        return False, "no saved model"
    trained_with = json.loads(meta.read_text()).get("sklearn_version")
    if trained_with != sklearn.__version__:
        return False, f"saved with scikit-learn {trained_with}, installed {sklearn.__version__}"
    try:
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            joblib.load(path).predict(pd.DataFrame([{"area": "Mirpur", "sqft": 1200, "bedrooms": 3, "bathrooms": 2}]))
        return True, "model is ready"
    except Exception as e:  # noqa: BLE001
        return False, f"cannot load ({e.__class__.__name__})"


def metrics(y_true, y_pred) -> dict:
    return {"r2": float(r2_score(y_true, y_pred)),
            "mae_bdt": float(mean_absolute_error(y_true, y_pred)),
            "mape": float(mean_absolute_percentage_error(y_true, y_pred))}


def main():
    import argparse

    ap = argparse.ArgumentParser(description="Train and compare the three models")
    ap.add_argument("--fast", action="store_true", help="use the known best settings, skip the grid search")
    ap.add_argument("--if-needed", action="store_true", help="only train when the saved model is missing or unusable")
    args = ap.parse_args()
    if args.if_needed:
        ok, why = model_is_usable()
        if ok:
            print("Model is ready - nothing to train.")
            return
        print(f"Training needed: {why}")
    if not DATA.exists():
        from ml import cleaning
        import sys as _sys
        _argv, _sys.argv = _sys.argv, ["ml.cleaning"]
        cleaning.main()
        _sys.argv = _argv
    MODEL_DIR.mkdir(exist_ok=True)
    (REPORTS / "figures").mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(DATA)
    X, y = df[FEATURES], df[TARGET]
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=SEED)
    cv = KFold(5, shuffle=True, random_state=SEED)
    print(f"Rows: {len(df)}  train: {len(X_tr)}  test: {len(X_te)}  areas: {df.area.nunique()}\n")

    rows, fitted = [], {}
    for name, (pipe, grid) in CANDIDATES.items():
        t0 = time.perf_counter()
        if args.fast:
            best = pipe.set_params(**FAST_PARAMS[name]).fit(X_tr, y_tr)
            params = {k.split("__")[-1]: v for k, v in FAST_PARAMS[name].items()}
        elif grid:
            search = GridSearchCV(pipe, grid, cv=cv, scoring="r2", n_jobs=-1).fit(X_tr, y_tr)
            best, params = search.best_estimator_, {k.split("__")[-1]: v for k, v in search.best_params_.items()}
        else:
            best, params = pipe.fit(X_tr, y_tr), {}
        cv_r2 = cross_val_score(best, X_tr, y_tr, cv=cv, scoring="r2")
        train_m, test_m = metrics(y_tr, best.predict(X_tr)), metrics(y_te, best.predict(X_te))
        t_pred = time.perf_counter(); best.predict(X_te.iloc[[0]]); one_ms = (time.perf_counter() - t_pred) * 1000
        rows.append({"model": name, "cv_r2_mean": float(cv_r2.mean()), "cv_r2_std": float(cv_r2.std()),
                     "train_r2": train_m["r2"], "test_r2": test_m["r2"], "test_mae_bdt": test_m["mae_bdt"],
                     "test_mape": test_m["mape"], "best_params": params,
                     "train_seconds": round(time.perf_counter() - t0, 1), "predict_ms_one_row": round(one_ms, 1)})
        fitted[name] = best
        print(f"{name:<18} CV R² {cv_r2.mean():.3f} ± {cv_r2.std():.3f} | TEST R² {test_m['r2']:.3f} | "
              f"TEST MAE ৳{test_m['mae_bdt']:,.0f} | MAPE {test_m['mape']:.1%}  {params}")

    table = pd.DataFrame(rows)
    best_name = table.sort_values("cv_r2_mean", ascending=False).iloc[0]["model"]
    best_pipe = fitted[best_name]
    joblib.dump(best_pipe, MODEL_DIR / "price_model.joblib", compress=3)

    areas = (df.groupby(["city", "area"])
             .agg(listings=("price_bdt", "size"), median_price_per_sqft=("price_per_sqft", "median"),
                  median_price_bdt=("price_bdt", "median"))
             .reset_index().sort_values("area"))
    meta = {
        "best_model": best_name,
        "selection_rule": "highest 5-fold cross-validated R² on the training split",
        "training_mode": "fast (saved best settings)" if args.fast else "full grid search",
        "features": FEATURES, "target": "price_bdt (learned as log price)",
        "rows": len(df), "train_rows": len(X_tr), "test_rows": len(X_te),
        "models": json.loads(table.to_json(orient="records")),
        "supported_cities": sorted(df.city.unique().tolist()),
        "locations": json.loads(areas.round(0).to_json(orient="records")),
        "input_ranges": {"sqft": [int(df.sqft.min()), int(df.sqft.max())],
                         "bedrooms": [int(df.bedrooms.min()), int(df.bedrooms.max())],
                         "bathrooms": [int(df.bathrooms.min()), int(df.bathrooms.max())]},
        "sklearn_version": sklearn.__version__,
        "trained_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
    }
    (MODEL_DIR / "model_meta.json").write_text(json.dumps(meta, indent=2))
    table.drop(columns="best_params").to_csv(REPORTS / "model_comparison.csv", index=False)
    _figures(table, y_te, best_pipe.predict(X_te), best_name)
    print(f"\nBest model: {best_name}  -> model/price_model.joblib (preprocessing + model in one Pipeline)")


def _figures(table, y_true, y_pred, best_name):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    green = "#3f8f5b"
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
    ax[0].bar(table["model"], table["test_r2"], color=["#a9d3b5", "#7fbf90", green])
    ax[0].set(title="Test R² (higher is better)", ylim=(0, 1))
    for i, v in enumerate(table["test_r2"]):
        ax[0].text(i, v + 0.02, f"{v:.3f}", ha="center")
    ax[1].bar(table["model"], table["test_mae_bdt"] / 1e5, color=["#a9d3b5", "#7fbf90", green])
    ax[1].set(title="Test MAE (lakh BDT, lower is better)")
    for i, v in enumerate(table["test_mae_bdt"] / 1e5):
        ax[1].text(i, v + 0.3, f"{v:.1f}", ha="center")
    fig.tight_layout(); fig.savefig(REPORTS / "figures" / "model_comparison.png", dpi=130); plt.close(fig)

    fig, ax = plt.subplots(figsize=(5, 5))
    ax.scatter(y_true / 1e5, y_pred / 1e5, s=12, alpha=0.6, color=green)
    lim = [0, max(y_true.max(), y_pred.max()) / 1e5 * 1.05]
    ax.plot(lim, lim, "k--", lw=1)
    ax.set(xlabel="Actual price (lakh BDT)", ylabel="Predicted price (lakh BDT)",
           title=f"{best_name}: test set", xscale="log", yscale="log")
    fig.tight_layout(); fig.savefig(REPORTS / "figures" / "predicted_vs_actual.png", dpi=130); plt.close(fig)


if __name__ == "__main__":
    main()
