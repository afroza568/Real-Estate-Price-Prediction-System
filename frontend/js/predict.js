"use strict";

const state = { locations: [], cities: [], active: -1, history: [] };
const form = $("#predict-form");
const citySel = $("#city");
const locInput = $("#location");
const locList = $("#location-list");
const resultBox = $("#result");
const btn = $("#estimate-btn");

const isBn = () => localStorage.getItem("site_lang") === "bn";

/* ---------------------------------------------------------- load areas */
async function loadLocations() {
  const r = await api("/locations");
  if (!r.ok) {
    citySel.innerHTML = `<option value="">${isBn() ? "তথ্য পাওয়া যায়নি" : "Unavailable"}</option>`;
    showError(r.data.error || (isBn() ? "সার্ভার থেকে এলাকার তথ্য লোড করা যায়নি।" : "Could not load locations from the server."));
    return;
  }
  state.locations = r.data.locations;
  state.cities = r.data.cities;
  citySel.innerHTML = `<option value="">${isBn() ? "শহর নির্বাচন করুন" : "Select a city"}</option>` +
    state.cities.map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("");
  if (state.cities.length === 1) citySel.value = state.cities[0];
  if (typeof prefillFromUrl === "function") prefillFromUrl();
}

function areasForCity() {
  const city = citySel.value;
  return state.locations.filter((l) => !city || l.city === city);
}

/* ------------------------------------------- searchable area dropdown */
function renderList() {
  const q = locInput.value.trim().toLowerCase();
  const items = areasForCity().filter((l) => l.area.toLowerCase().includes(q));
  if (state.active >= items.length) state.active = items.length - 1;
  locList.innerHTML = items.length
    ? items.map((l, i) => `<li role="option" id="opt-${i}" data-area="${escapeHtml(l.area)}" aria-selected="${i === state.active}">
        ${escapeHtml(l.area)} <small>${l.listings ? l.listings + (isBn() ? " টি প্রোপার্টি" : " listings") : ""}</small></li>`).join("")
    : `<li class="empty">${isBn() ? `“${escapeHtml(locInput.value)}” নামে কোনো এলাকা পাওয়া যায়নি` : `No supported area matches “${escapeHtml(locInput.value)}”`}</li>`;
  locList.classList.add("open");
  locInput.setAttribute("aria-expanded", "true");
  if (state.active >= 0) locInput.setAttribute("aria-activedescendant", "opt-" + state.active);
}
function closeList() {
  locList.classList.remove("open");
  locInput.setAttribute("aria-expanded", "false");
  locInput.removeAttribute("aria-activedescendant");
  state.active = -1;
}
function chooseArea(name) {
  locInput.value = name;
  closeList();
  clearField("location");
}
locInput.addEventListener("input", () => { state.active = -1; renderList(); });
locInput.addEventListener("focus", renderList);
locInput.addEventListener("blur", () => setTimeout(closeList, 150));
locInput.addEventListener("keydown", (e) => {
  const opts = $$("li[data-area]", locList);
  if (e.key === "ArrowDown") { e.preventDefault(); if (!locList.classList.contains("open")) renderList(); state.active = Math.min(state.active + 1, opts.length - 1); renderList(); }
  else if (e.key === "ArrowUp") { e.preventDefault(); state.active = Math.max(state.active - 1, 0); renderList(); }
  else if (e.key === "Enter" && locList.classList.contains("open") && state.active >= 0 && opts[state.active]) { e.preventDefault(); chooseArea(opts[state.active].dataset.area); }
  else if (e.key === "Escape") closeList();
});
locList.addEventListener("mousedown", (e) => {
  const li = e.target.closest("li[data-area]");
  if (li) { e.preventDefault(); chooseArea(li.dataset.area); }
});
citySel.addEventListener("change", () => { clearField("city"); if (document.activeElement === locInput) renderList(); });

/* ------------------------------------------------------------ validation */
function setField(name, msg) {
  const f = $("#f-" + name);
  f.classList.add("invalid");
  $(".msg", f).textContent = msg;
  $("input, select", f).setAttribute("aria-invalid", "true");
}
function clearField(name) {
  const f = $("#f-" + name);
  if (!f) return;
  f.classList.remove("invalid");
  $("input, select", f).removeAttribute("aria-invalid");
}
["sqft", "bedrooms", "bathrooms"].forEach((n) => $("#" + n).addEventListener("input", () => clearField(n)));

function readForm() {
  return {
    city: citySel.value,
    location: locInput.value.trim(),
    sqft: $("#sqft").value.trim(),
    bedrooms: $("#bedrooms").value.trim(),
    bathrooms: $("#bathrooms").value.trim(),
  };
}

/** Client-side checks mirror the backend's so errors appear instantly. */
function validate(v) {
  const errs = {};
  const bn = isBn();
  if (!v.city) errs.city = bn ? "অনুগ্রহ করে শহর নির্বাচন করুন।" : "Please select a city.";
  if (!v.location) errs.location = bn ? "অনুগ্রহ করে এলাকা নির্বাচন করুন।" : "Please choose an area.";
  else if (!state.locations.some((l) => l.area.toLowerCase() === v.location.toLowerCase() && (!v.city || l.city === v.city)))
    errs.location = bn ? `“${v.location}” তালিকাভুক্ত এলাকা নয়। তালিকা থেকে বেছে নিন।` : `“${v.location}” is not a supported area. Pick one from the list.`;
  
  const num = (key, labelEn, labelBn, lo, hi, int) => {
    const label = bn ? labelBn : labelEn;
    if (v[key] === "") { errs[key] = bn ? `${label} দেওয়া আবশ্যক।` : `${label} is required.`; return; }
    const x = Number(v[key]);
    if (!Number.isFinite(x)) errs[key] = bn ? `${label} অবশ্যই সংখ্যায় হতে হবে।` : `${label} must be a number.`;
    else if (x <= 0) errs[key] = bn ? `${label} ০-এর বেশি হতে হবে।` : `${label} must be greater than 0.`;
    else if (int && !Number.isInteger(x)) errs[key] = bn ? `${label} পূর্ণসংখ্যা হতে হবে।` : `${label} must be a whole number.`;
    else if (x < lo || x > hi) errs[key] = bn ? `${label} ${groupBD(lo)} থেকে ${groupBD(hi)}-এর মধ্যে হতে হবে।` : `${label} must be between ${groupBD(lo)} and ${groupBD(hi)}.`;
  };
  num("sqft", "Size (sqft)", "আয়তন (বর্গফুট)", 300, 10000, false);
  num("bedrooms", "Bedrooms", "বেডরুম সংখ্যা", 1, 8, true);
  num("bathrooms", "Bathrooms", "বাথরুম সংখ্যা", 1, 8, true);
  if (!errs.sqft && !errs.bedrooms && Number(v.sqft) / Number(v.bedrooms) < 150)
    errs.sqft = bn ? "এতগুলো বেডরুমের তুলনায় ফ্ল্যাটের আয়তন অনেক ছোট।" : "Size is too small for that many bedrooms (less than 150 sqft per bedroom).";
  return errs;
}

/* --------------------------------------------------------------- submit */
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  ["city", "location", "sqft", "bedrooms", "bathrooms"].forEach(clearField);
  const v = readForm();
  const errs = validate(v);
  const bn = isBn();
  if (Object.keys(errs).length) {
    Object.entries(errs).forEach(([k, m]) => setField(k, m));
    showError(bn ? "অনুগ্রহ করে লাল চিহ্নিত ঘরগুলো সঠিকভাবে পূরণ করুন।" : "Please fix the highlighted fields.", errs);
    $("#f-" + Object.keys(errs)[0] + " input, #f-" + Object.keys(errs)[0] + " select")?.focus();
    return;
  }
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner" aria-hidden="true"></span> ${bn ? "হিসাব করা হচ্ছে…" : "Estimating…"}`;
  const body = { city: v.city, location: v.location, sqft: Number(v.sqft), bedrooms: Number(v.bedrooms), bathrooms: Number(v.bathrooms) };
  const r = await api("/predict", { method: "POST", body: JSON.stringify(body) });
  btn.disabled = false;
  btn.textContent = bn ? "দাম যাচাই করুন" : "Estimate Price";
  if (!r.ok) {
    if (r.data.fields) Object.entries(r.data.fields).forEach(([k, m]) => setField(k, m));
    showError(r.data.error || (bn ? "সার্ভারে সমস্যা হয়েছে, আবার চেষ্টা করুন।" : `Server error (${r.status}).`), r.data.fields);
    return;
  }
  showResult(r.data);
});

/* --------------------------------------------------------------- output */
function showError(message, fields) {
  const bn = isBn();
  const list = fields ? `<ul>${Object.values(fields).map((m) => `<li>${escapeHtml(m)}</li>`).join("")}</ul>` : "";
  resultBox.innerHTML = `<h2>${bn ? "দাম হিসাব করা সম্ভব হয়নি" : "Could not estimate"}</h2>
    <div class="alert alert-error" id="error-message" role="alert"><b>${escapeHtml(message)}</b>${list}</div>`;
}

function showResult(d) {
  const bn = isBn();
  const loc = state.locations.find((l) => l.area === d.input.location);
  const median = loc && loc.median_price_per_sqft;
  const diff = median ? ((d.price_per_sqft_bdt / median - 1) * 100) : null;
  
  resultBox.innerHTML = `
    <span class="badge">${bn ? "বর্তমান বাজারদর বিশ্লেষণ" : "Market Valuation"}</span>
    <p class="muted" style="margin:14px 0 0">${bn ? "সম্ভাব্য বাজারমূল্য" : "Estimated market price"}</p>
    <div class="price" id="price-output">${taka(d.estimated_price_bdt)}</div>
    <p class="muted" style="margin:0">≈ ${inWords(d.estimated_price_bdt)} ${bn ? "টাকা" : "taka"} · ${escapeHtml(d.input.location)}, ${escapeHtml(d.input.city)} · ${groupBD(d.input.sqft)} ${bn ? "বর্গফুট" : "sqft"} · ${d.input.bedrooms} ${bn ? "বেড" : "bed"} / ${d.input.bathrooms} ${bn ? "বাথ" : "bath"}</p>
    <div class="kpis">
      <div class="kpi"><span>${bn ? "প্রতি বর্গফুটের দাম" : "Price per sqft"}</span><b>৳${groupBD(d.price_per_sqft_bdt)}</b></div>
      <div class="kpi"><span>${bn ? "এলাকার গড় দাম/বর্গফুট" : "Area median per sqft"}</span><b>${median ? "৳" + groupBD(median) : "—"}</b></div>
      <div class="kpi"><span>${bn ? "এলাকার গড়ের তুলনায়" : "vs. area median"}</span><b>${diff == null ? "—" : (diff >= 0 ? "+" : "") + diff.toFixed(0) + "%"}</b></div>
    </div>
    <p class="hint" style="margin-top:16px">${bn ? "* এটি বর্তমান বাজারদরের ওপর ভিত্তি করে একটি আনুমানিক হিসাব।" : "* This estimate reflects current neighborhood market trends."}</p>
  `;

  addHistory(d);
}

/* -------------------------------------------------------------- history */
function addHistory(d) {
  const card = $("#history-card");
  const tbody = $("#history tbody");
  if (!card || !tbody) return;
  const bn = isBn();
  const time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  state.history.unshift({ ...d, time });
  card.hidden = false;
  tbody.innerHTML = state.history.slice(0, 5).map((h) => `
${escapeHtml(h.input.location)}
${groupBD(h.input.sqft)}\({h.input.bedrooms}/\){h.input.bathrooms}${taka(h.estimated_price_bdt)}${h.time}`).join("");
}
function prefillFromUrl() {
const params = new URLSearchParams(location.search);
const area = params.get("area");
const city = params.get("city");
if (city) citySel.value = city;
if (area) {
const match = state.locations.find((l) => l.area.toLowerCase() === area.toLowerCase());
if (match) {
citySel.value = match.city;
locInput.value = match.area;
}
}
}
loadLocations();
