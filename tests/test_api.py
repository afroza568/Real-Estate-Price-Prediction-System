"""API tests (pytest + Flask test client).   Run:  pytest -q"""
import time

import pytest

from backend.app import app, store

VALID = {"city": "Dhaka", "location": "Mirpur", "sqft": 1200, "bedrooms": 3, "bathrooms": 2}


@pytest.fixture()
def client():
    return app.test_client()


def test_model_is_loaded():
    assert store.ready, "model/price_model.joblib should be loaded - run python -m ml.train"


def test_locations_lists_supported_areas(client):
    r = client.get("/locations")
    assert r.status_code == 200
    body = r.get_json()
    assert body["cities"] == ["Dhaka"]
    areas = {l["area"] for l in body["locations"]}
    assert {"Mirpur", "Dhanmondi", "Gulshan 2"} <= areas
    assert body["count"] == len(body["locations"]) >= 40


def test_valid_input_returns_price_in_bdt(client):
    r = client.post("/predict", json=VALID)
    assert r.status_code == 200
    body = r.get_json()
    assert body["ok"] and body["mode"] == "model"
    assert 1_000_000 < body["estimated_price_bdt"] < 50_000_000
    assert body["estimated_price_text"].startswith("৳")


def test_location_is_case_insensitive(client):
    r = client.post("/predict", json={**VALID, "location": "mirpur", "city": "dhaka"})
    assert r.status_code == 200
    assert r.get_json()["input"]["location"] == "Mirpur"


def test_bigger_flat_costs_more(client):
    small = client.post("/predict", json={**VALID, "sqft": 900}).get_json()["estimated_price_bdt"]
    big = client.post("/predict", json={**VALID, "sqft": 2000}).get_json()["estimated_price_bdt"]
    assert big > small


def test_gulshan_costs_more_than_mirpur(client):
    a = client.post("/predict", json={**VALID, "location": "Gulshan 2"}).get_json()["estimated_price_bdt"]
    b = client.post("/predict", json=VALID).get_json()["estimated_price_bdt"]
    assert a > b


@pytest.mark.parametrize("body", [{}, {"city": "", "location": "", "sqft": "", "bedrooms": "", "bathrooms": ""}])
def test_empty_input_is_rejected(client, body):
    r = client.post("/predict", json=body)
    assert r.status_code == 422
    fields = r.get_json()["fields"]
    assert set(fields) == {"city", "location", "sqft", "bedrooms", "bathrooms"}


@pytest.mark.parametrize("field,value", [("sqft", -1200), ("sqft", 0), ("bedrooms", -3), ("bathrooms", -1)])
def test_negative_or_zero_is_rejected(client, field, value):
    r = client.post("/predict", json={**VALID, field: value})
    assert r.status_code == 422
    assert "greater than 0" in r.get_json()["fields"][field]


@pytest.mark.parametrize("field,value,msg", [
    ("sqft", "abc", "must be a number"),
    ("bedrooms", 2.5, "whole number"),
    ("sqft", 50_000, "between"),
    ("bedrooms", 20, "between"),
])
def test_bad_numbers_are_rejected(client, field, value, msg):
    r = client.post("/predict", json={**VALID, field: value})
    assert r.status_code == 422
    assert msg in r.get_json()["fields"][field]


def test_unsupported_location(client):
    r = client.post("/predict", json={**VALID, "location": "Atlantis"})
    assert r.status_code == 422
    assert "not supported" in r.get_json()["fields"]["location"]


def test_unsupported_city(client):
    r = client.post("/predict", json={**VALID, "city": "Chattogram"})
    assert r.status_code == 422
    assert "not supported" in r.get_json()["fields"]["city"]


def test_not_json_body(client):
    r = client.post("/predict", data="hello", content_type="text/plain")
    assert r.status_code == 400


def test_wrong_method(client):
    assert client.get("/predict").status_code == 405


def test_response_time_under_two_seconds(client):
    times = []
    for _ in range(30):
        t0 = time.perf_counter()
        assert client.post("/predict", json=VALID).status_code == 200
        times.append(time.perf_counter() - t0)
    assert max(times) < 2.0


def test_pages_are_served(client):
    for page in ["index", "areas", "model", "data", "testing", "api", "about"]:
        r = client.get(f"/{page}.html")
        assert r.status_code == 200, page
        assert b"<nav" in r.data
