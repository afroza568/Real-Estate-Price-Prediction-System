/* Areas page: searchable, sortable table from GET /locations */
"use strict";
let rows = [], sortKey = "listings", asc = false;
const tbody = $("#areas-table tbody");

function render() {
  const q = $("#area-search").value.trim().toLowerCase();
  const list = rows.filter((r) => r.area.toLowerCase().includes(q))
    .sort((a, b) => {
      const x = a[sortKey], y = b[sortKey];
      return (typeof x === "string" ? x.localeCompare(y) : x - y) * (asc ? 1 : -1);
    });
  const max = Math.max(...rows.map((r) => r.median_price_per_sqft || 0));
  $("#area-count").textContent = `${list.length} of ${rows.length} areas`;
  tbody.innerHTML = list.length ? list.map((r) => `<tr>
      <td><b>${escapeHtml(r.area)}</b></td><td>${escapeHtml(r.city)}</td>
      <td class="num">${r.listings}</td>
      <td class="num">৳${groupBD(r.median_price_per_sqft)}</td>
      <td style="min-width:120px"><div class="bar-bg"><div class="bar" style="width:${(r.median_price_per_sqft / max) * 100}%"></div></div></td>
      <td class="num">${r.median_price_bdt ? "৳" + inWords(r.median_price_bdt) : "—"}</td>
      <td><a href="index.html?area=${encodeURIComponent(r.area)}">Estimate →</a></td></tr>`).join("")
    : `<tr><td colspan="7" class="muted">No area matches “${escapeHtml(q)}”. This area is not supported yet.</td></tr>`;
}

$$("th.sortable").forEach((th) => th.addEventListener("click", () => {
  asc = sortKey === th.dataset.key ? !asc : th.dataset.key === "area";
  sortKey = th.dataset.key;
  render();
}));
$("#area-search").addEventListener("input", render);

(async () => {
  const r = await api("/locations");
  if (!r.ok) { tbody.innerHTML = `<tr><td colspan="7"><div class="alert alert-error">${escapeHtml(r.data.error)}</div></td></tr>`; return; }
  rows = r.data.locations;
  render();
})();
