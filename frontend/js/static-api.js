/* Static mode: stands in for the Flask API when the site is hosted without a server.
   Same routes, same JSON shapes, same validation messages as backend/app.py.
   POST /predict evaluates the exported Random Forest (data/model.json) in the browser. */
"use strict";
(function () {
  if (!window.STATIC_MODE) return;
  const cache = {};
  const getJSON = (f) => (cache[f] ||= fetch(f).then((r) => { if (!r.ok) throw new Error(f + " missing"); return r.json(); }));
  const LIMITS = { sqft: [300, 10000], bedrooms: [1, 8], bathrooms: [1, 8] };
  const LABEL = { sqft: "Size (sqft)", bedrooms: "Bedrooms", bathrooms: "Bathrooms" };

  function number(p, name, errors, integer) {
    const raw = p[name], label = LABEL[name];
    if (raw === undefined || raw === null || (typeof raw === "string" && raw.trim() === "")) { errors[name] = `${label} is required.`; return null; }
    if (typeof raw === "boolean") { errors[name] = `${label} must be a number.`; return null; }
    const v = Number(raw);
    if (!Number.isFinite(v)) { errors[name] = `${label} must be a number.`; return null; }
    if (v <= 0) { errors[name] = `${label} must be greater than 0.`; return null; }
    if (integer && !Number.isInteger(v)) { errors[name] = `${label} must be a whole number.`; return null; }
    const [lo, hi] = LIMITS[name];
    if (v < lo || v > hi) { errors[name] = `${label} must be between ${lo.toLocaleString("en-US")} and ${hi.toLocaleString("en-US")}.`; return null; }
    return v;
  }

  function validate(p, areas) {
    const errors = {}, clean = {};
    const city = String(p.city ?? "").trim(), loc = String(p.location ?? "").trim();
    const cities = [...new Set(areas.map((a) => a.city))];
    if (!city) errors.city = "City is required.";
    else if (!cities.some((c) => c.toLowerCase() === city.toLowerCase()))
      errors.city = `City '${city}' is not supported. Supported: ${cities.sort().join(", ")}.`;
    if (!loc) errors.location = "Location (area) is required.";
    else {
      const m = areas.find((a) => a.area.toLowerCase() === loc.toLowerCase() && (!city || a.city.toLowerCase() === city.toLowerCase()));
      if (!m) errors.location = `Location '${loc}' is not supported. Choose an area from the list (GET /locations).`;
      else { clean.location = m.area; clean.city = m.city; }
    }
    clean.sqft = number(p, "sqft", errors, false);
    clean.bedrooms = number(p, "bedrooms", errors, true);
    clean.bathrooms = number(p, "bathrooms", errors, true);
    if (!Object.keys(errors).length && clean.sqft / clean.bedrooms < 150)
      errors.sqft = "Size is too small for that many bedrooms (less than 150 sqft per bedroom).";
    return { clean, errors };
  }

  /* Random Forest exactly like scikit-learn: inputs are float32, go left when x <= threshold */
  function predict(model, d) {
    const x = new Float64Array(model.n_features);
    const ai = model.areas.indexOf(d.location);
    if (ai >= 0) x[ai] = 1;
    x[model.sqft.index] = (d.sqft - model.sqft.mean) / model.sqft.scale;
    x[model.rooms.index[0]] = (d.bedrooms - model.rooms.mean[0]) / model.rooms.scale[0];
    x[model.rooms.index[1]] = (d.bathrooms - model.rooms.mean[1]) / model.rooms.scale[1];
    const xf = Array.from(x, Math.fround);
    let sum = 0;
    for (const t of model.trees) {
      let n = 0;
      while (t.l[n] !== -1) n = xf[t.f[n]] <= t.t[n] ? t.l[n] : t.r[n];
      sum += t.v[n];
    }
    return Math.exp(sum / model.trees.length);
  }

  const words = (n) => (n >= 1e7 ? (n / 1e7).toFixed(2) + " crore" : n >= 1e5 ? (n / 1e5).toFixed(1) + " lakh" : Math.round(n).toLocaleString("en-US"));
  const group = (n) => { const s = String(Math.round(n)); return s.length <= 3 ? s : s.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," + s.slice(-3); };
  const reply = (status, data) => ({ ok: status < 400, status, data });

  async function handle(path, opts) {
    const method = (opts.method || "GET").toUpperCase();
    const route = path.split("?")[0];
    if (route === "/health") {
      const info = await getJSON("data/model-info.json");
      return reply(200, { ok: true, model_loaded: true, mode: "model", model: info.best_model + " (in browser)" });
    }
    const files = { "/locations": "data/locations.json", "/model-info": "data/model-info.json",
                    "/data-summary": "data/data-summary.json", "/test-results": "data/test-results.json" };
    if (files[route] && method === "GET") {
      try { return reply(200, await getJSON(files[route])); }
      catch { return reply(404, { ok: false, error: "Not available in the static build." }); }
    }
    if (route === "/predict") {
      if (method !== "POST") return reply(405, { ok: false, error: "Use POST /predict with a JSON body." });
      let p;
      try { p = JSON.parse(opts.body || ""); } catch { p = null; }
      if (!p || typeof p !== "object" || Array.isArray(p))
        return reply(400, { ok: false, error: 'Send a JSON body like {"city": "Dhaka", "location": "Mirpur", "sqft": 1200, "bedrooms": 3, "bathrooms": 2}.' });
      const locs = (await getJSON("data/locations.json")).locations;
      const { clean, errors } = validate(p, locs);
      if (Object.keys(errors).length) return reply(422, { ok: false, error: "Please fix the highlighted fields.", fields: errors });
      const [model, info] = await Promise.all([getJSON("data/model.json"), getJSON("data/model-info.json")]);
      const t0 = performance.now();
      const price = Math.round(predict(model, clean) / 1000) * 1000;
      return reply(200, {
        ok: true, mode: "model", input: clean,
        estimated_price_bdt: price,
        estimated_price_text: `৳${group(price)} (≈ ${words(price)} taka)`,
        price_per_sqft_bdt: Math.round(price / clean.sqft),
        model: info.best_model,
        prediction_ms: Math.round((performance.now() - t0) * 10) / 10,
        note: "Statistical estimate from listing prices on pbazaar.com, not a certified valuation. (Static demo: the model runs in your browser.)",
      });
    }
    return reply(404, { ok: false, error: "Unknown endpoint." });
  }

  // replace the network call used by every page (common.js) with the local handler
  window.__staticApi = async (path, options = {}) => {
    const t0 = performance.now();
    try {
      const r = await handle(path, options);
      return { ...r, ms: Math.round(performance.now() - t0) };
    } catch (e) {
      return { ok: false, status: 0, data: { error: "Could not load the model files: " + e.message }, ms: Math.round(performance.now() - t0) };
    }
  };
  window.__staticPredict = predict;
})();
