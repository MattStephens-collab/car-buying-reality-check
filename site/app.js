// Car-Buying Reality Check front end. Plain JavaScript, no build step, no libraries.
// Data: data/index.json (one row per car), data/cars/<slug>.json (full record), data/recent.json.
"use strict";
const $ = (id) => document.getElementById(id);
const BASE = document.querySelector('meta[name="cbrc-base"]')?.content || "./";
const PAGE_SLUG = document.querySelector('meta[name="cbrc-slug"]')?.content || "";
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const n = (x) => (x == null ? "–" : Number(x).toLocaleString("en-US"));
const norm = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]/g, "");
const lower = (s) => String(s || "").toLowerCase();
const stars = (x) => (x == null ? '<span class="quiet">not rated</span>' : `<span class="stars" aria-label="${x} of 5 stars">${"★".repeat(x)}${"☆".repeat(5 - x)}</span>`);
const title = (c) => `${c.year} ${c.make} ${c.model}`;
const track = (a, b) => window.track && window.track(a, b);
const uniq = (a) => [...new Set(a)];

if (PAGE_SLUG) document.body.classList.add("carpage");
let index = [], bySlug = {}, recent = null, compare = [], yearMode = "first_3_years";
try { compare = JSON.parse(localStorage.getItem("cbrc-compare") || "[]"); } catch { compare = []; }
const cache = {};

async function getJSON(path) {
  const r = await fetch(BASE + path);
  if (!r.ok) throw new Error(`${r.status} for ${path}`);
  return r.json();
}
function getCar(slug) {
  if (!cache[slug]) cache[slug] = getJSON(`data/cars/${slug}.json`).catch((e) => { delete cache[slug]; throw e; });
  return cache[slug];
}
const carHref = (slug) => `${BASE}cars/${slug}/`;
const carLink = (slug) => (PAGE_SLUG ? carHref(slug) : "#" + slug);

// ---------- pickers and search ----------
function fill(el, values, keep) {
  el.innerHTML = values.map((v) => `<option value="${esc(v)}">${esc(v)}</option>`).join("");
  if (values.map(String).includes(String(keep))) el.value = keep;
}
function syncPickers(keep = {}) {
  fill($("make"), uniq(index.map((c) => c.make)).sort(), keep.make ?? $("make").value);
  fill($("model"), uniq(index.filter((c) => c.make === $("make").value).map((c) => c.model)).sort(), keep.model ?? $("model").value);
  fill($("year"), uniq(index.filter((c) => c.make === $("make").value && c.model === $("model").value).map((c) => c.year)).sort((a, b) => b - a), keep.year ?? $("year").value);
}
const picked = () => index.find((c) => c.make === $("make").value && c.model === $("model").value && String(c.year) === $("year").value);

function searchText(q) {
  const year = (q.match(/\b(19|20)\d{2}\b/) || [])[0];
  const rest = norm(q.replace(/\b(19|20)\d{2}\b/, ""));
  if (!rest) return null;
  const hits = index.filter((c) => norm(c.make + c.model).includes(rest) || norm(c.model).startsWith(rest) || norm(c.model + c.make).includes(rest));
  if (!hits.length) return null;
  const models = uniq(hits.map((c) => c.make + " " + c.model));
  if (models.length > 1) {
    const exactModel = hits.filter((c) => norm(c.model) === rest || norm(c.make + c.model) === rest);
    if (uniq(exactModel.map((c) => c.make + " " + c.model)).length === 1) return pickYear(exactModel, year);
    return { msg: `Several models match: ${models.slice(0, 6).map(esc).join(", ")}. Type more of the name.` };
  }
  return pickYear(hits, year);
}
function pickYear(hits, year) {
  if (!year) return { car: hits.sort((a, b) => b.year - a.year)[0] };
  const exact = hits.find((c) => String(c.year) === year);
  if (exact) return { car: exact };
  return { msg: `No ${year} ${esc(hits[0].make)} ${esc(hits[0].model)} in this build. Years here: ${uniq(hits.map((c) => c.year)).sort().join(", ")}.` };
}

async function searchVin(vin) {
  $("find-msg").textContent = "Decoding the VIN with NHTSA…";
  const r = await fetch(`https://vpic.nhtsa.dot.gov/api/vehicles/DecodeVinValues/${vin}?format=json`).then((x) => x.json());
  const v = (r.Results || [])[0] || {};
  const year = Number(v.ModelYear), make = norm(v.Make), model = norm(v.Model);
  if (!year || !make) return { msg: `NHTSA couldn't decode that VIN (${esc(v.ErrorText || "unknown error")}).` };
  const car = index.find((c) => c.year === year && norm(c.make) === make && (norm(c.model) === model || norm(c.model).includes(model) || model.includes(norm(c.model))));
  const label = `${year} ${v.Make} ${v.Model}${v.Trim ? " " + v.Trim : ""}`;
  const check = `<a href="https://www.nhtsa.gov/recalls?vin=${vin}" target="_blank" rel="noopener">check its open recalls at nhtsa.gov</a>`;
  track("vin", car ? "found" : "not-in-build");
  if (car) return { car, msg: `That VIN is a ${esc(label)}. To see recalls still open on this exact car, ${check}.` };
  return { msg: `That VIN is a ${esc(label)}, which isn't in this build yet. You can still ${check}.` };
}

async function onFind(e) {
  e.preventDefault();
  const q = $("q").value.trim();
  if (!q) return;
  const vin = q.replace(/\s/g, "").toUpperCase();
  let res;
  try { res = /^[A-HJ-NPR-Z0-9]{17}$/.test(vin) ? await searchVin(vin) : searchText(q); }
  catch { res = { msg: "Couldn't reach NHTSA to decode the VIN. Try the year, make and model instead." }; }
  if (!res) res = { msg: `Nothing in this build matches "${esc(q)}". The full list is below.` };
  $("find-msg").innerHTML = res.msg || "";
  if (res.car) { go(res.car.slug); track("search", vin.length === 17 ? "vin" : "text"); }
}

// ---------- the record ----------
function go(slug) {
  if (PAGE_SLUG && slug !== PAGE_SLUG) { location.href = carHref(slug); return; }
  if (!PAGE_SLUG && location.hash.slice(1) !== slug) history.replaceState(null, "", "#" + slug);
  const c = bySlug[slug];
  if (c) syncPickers({ make: c.make, model: c.model, year: c.year });
  showCar(slug);
}

const figure = (cls, label, big, text) => `<section class="fig ${cls}"><h3>${label}</h3><b>${big}</b><p>${text}</p></section>`;

function yearsStrip(c) {
  const fam = index.filter((x) => x.make === c.make && x.model === c.model).sort((a, b) => a.year - b.year);
  if (fam.length < 2) return "";
  const vals = fam.map((x) => x[yearMode]);
  const max = Math.max(1, ...vals.filter((v) => v != null));
  const how = yearMode === "first_3_years"
    ? "Owner complaints filed by the end of the second year after the model year, so every year gets the same amount of time. Striped years haven't had that long yet."
    : "All owner complaints filed so far. Older years have had more time to collect them.";
  const other = yearMode === "first_3_years" ? ["complaints", "all complaints so far"] : ["first_3_years", "first 3 years only"];
  return `<section class="years"><h3>Every model year of the ${esc(c.make)} ${esc(c.model)}</h3>
    <p class="how">${how} <button class="textbtn" data-mode="${other[0]}">Show ${other[1]}</button></p>
    <div class="ybars" role="list">${fam.map((x) => {
      const v = x[yearMode];
      const h = v == null ? 100 : Math.max(1.5, (100 * v) / max);
      return `<button class="ybar${x.slug === c.slug ? " cur" : ""}${v == null ? " na" : ""}" role="listitem" data-slug="${x.slug}" type="button"
        aria-label="${x.year}: ${v == null ? "not three years yet" : n(v) + " complaints"}"><em>${v == null ? "" : n(v)}</em><i style="height:${h}%"></i><span>${x.year}</span></button>`;
    }).join("")}</div></section>`;
}

async function showCar(slug) {
  let c;
  try { c = await getCar(slug); } catch (e) { $("car").innerHTML = `<p class="note">Couldn't load this car (${esc(e.message)}).</p>`; return; }
  const cp = c.complaints;
  const park = c.recalls.filter((r) => r.park_it || r.park_outside);
  const best = Math.max(0, ...c.ratings.map((r) => r.overall || 0));
  const mpg = c.fuel.filter((f) => f.mpg_combined).map((f) => f.mpg_combined);
  const ev = c.fuel.length > 0 && c.fuel.every((f) => f.electric);
  const cost = c.fuel.filter((f) => f.annual_fuel_cost).map((f) => f.annual_fuel_cost);
  const range = (a) => (Math.min(...a) === Math.max(...a) ? n(a[0]) : `${n(Math.min(...a))}–${n(Math.max(...a))}`);
  const inCompare = compare.includes(slug);
  const maxC = Math.max(1, ...cp.top_components.map(([, k]) => k)), maxY = Math.max(1, ...cp.by_year_filed.map(([, k]) => k));
  document.title = `${title(c)}: recalls, complaints, crash tests and mpg · Car-Buying Reality Check`;
  const nRated = c.ratings.length;

  $("car").innerHTML = `<div class="sticker">
    <header class="st-head"><h2><small>Federal record</small>${esc(title(c))}</h2>
      <div class="st-actions"><button class="btn${inCompare ? " on" : ""}" id="cmp-btn" type="button">${inCompare ? "In compare ✓" : "+ Compare"}</button>
      ${PAGE_SLUG ? "" : `<a class="btn" href="${carHref(slug)}">Own page</a>`}</div></header>
    ${c.stale_since ? `<p class="stale">NHTSA didn't answer for this car in the latest weekly run, so this shows the last good data, from ${esc(c.stale_since)}.</p>` : ""}
    <div class="figs">
      ${figure(park.length ? "warn" : "", "Recalls", c.recalls.length, park.length ? `<span class="flag">${park.length} park-it or park-outside</span>` : "Safety recalls NHTSA lists for this model year.")}
      ${figure("", "Owner complaints", n(cp.total), `${cp.first_3_years != null ? `${n(cp.first_3_years)} in its first three years. ` : ""}${n(cp.crashes)} mention a crash, ${n(cp.fires)} a fire.`)}
      ${figure("", "Crash tests", best ? `${best}<small>of 5 ★</small>` : "–", best ? `Best NHTSA overall rating across ${nRated} tested version${nRated === 1 ? "" : "s"}.` : "NHTSA didn't publish an overall 5-star rating for this model year.")}
      ${figure("", ev ? "Efficiency" : "Fuel economy", mpg.length ? `${range(mpg)}<small>${ev ? "MPGe" : "mpg"}</small>` : "–", mpg.length ? `EPA combined, all versions${cost.length ? `. EPA puts ${ev ? "electricity" : "fuel"} at $${range(cost)} a year` : ""}.` : c.fuel_error ? "FuelEconomy.gov was down during this build." : "No EPA match for this name yet.")}
    </div>
    ${(c.nhtsa_names || []).length > 1 ? `<p class="names">Includes records NHTSA files under: <span class="mono">${c.nhtsa_names.map(esc).join(" · ")}</span></p>` : ""}
    ${yearsStrip(c)}
    <div class="secs">
      <section class="sec"><h3>What owners complain about</h3><p class="how">Problem areas named in complaints. One complaint can name several.</p>
        <div class="hbars">${cp.top_components.map(([name, k]) => `<div class="hbar"><span title="${esc(name)}">${esc(name)}</span><i style="width:${(100 * k) / maxC}%"></i><em>${n(k)}</em></div>`).join("") || "<p class='note'>No complaints on file.</p>"}</div></section>
      <section class="sec"><h3>Complaints by year filed</h3><p class="how">When owners reported problems. This year is partial.</p>
        <div class="hbars">${cp.by_year_filed.map(([y, k]) => `<div class="hbar"><span>${esc(y)}</span><i style="width:${(100 * k) / maxY}%"></i><em>${n(k)}</em></div>`).join("") || "<p class='note'>None yet.</p>"}</div></section>
      <section class="sec wide"><h3>Recalls (${c.recalls.length})</h3><p class="how">Tap a recall for the risk and the fix. Dealers repair recalls for free, but a used car may still have one open.</p>
        ${c.recalls.map((r) => `<details class="recall"><summary><b>${r.park_it ? '<span class="flag">Park it</span>' : r.park_outside ? '<span class="flag">Park outside</span>' : ""}${esc(r.component)}</b><span class="mono">${esc(r.campaign)} · ${esc(r.date)}</span><p>${esc(r.summary)}</p></summary>
          <dl><dt>Risk</dt><dd>${esc(r.consequence || "Not stated")}</dd><dt>Fix</dt><dd>${esc(r.remedy || "Not stated")}</dd></dl></details>`).join("") || "<p class='note'>No recalls on file for this model year.</p>"}</section>
      <section class="sec"><h3>Crash-test ratings</h3><p class="how">NHTSA 5-Star Safety Ratings, by tested version.</p>
        <div class="scroll"><table class="grid"><thead><tr><th>Version</th><th>Overall</th><th>Front</th><th>Side</th><th>Rollover</th></tr></thead><tbody>
        ${c.ratings.map((r) => `<tr><td>${esc(r.variant)}</td><td>${stars(r.overall)}</td><td>${stars(r.front)}</td><td>${stars(r.side)}</td><td>${stars(r.rollover)}</td></tr>`).join("") || "<tr><td colspan=5>Not rated by NHTSA</td></tr>"}</tbody></table></div></section>
      <section class="sec"><h3>${ev ? "Efficiency" : "Fuel economy"} (EPA)</h3><p class="how">Every EPA-tested version. Yearly cost is EPA's estimate at its own fuel price and 15,000 miles.</p>
        ${c.fuel.length ? `<div class="scroll"><table class="grid"><thead><tr><th>Version</th><th class="n">City</th><th class="n">Hwy</th><th class="n">Comb.</th><th class="n">$/yr</th></tr></thead><tbody>
        ${c.fuel.map((f) => `<tr><td>${esc(f.epa_model)}<br><small class="quiet">${esc(f.option)}</small></td><td class="n">${n(f.mpg_city)}</td><td class="n">${n(f.mpg_highway)}</td><td class="n">${n(f.mpg_combined)}</td><td class="n">${f.annual_fuel_cost ? "$" + n(f.annual_fuel_cost) : "–"}</td></tr>`).join("")}</tbody></table></div>`
        : `<p class="note">${c.fuel_error ? "FuelEconomy.gov was down for maintenance during this build; the next weekly run fills this in." : "No EPA match for this model name yet."}</p>`}</section>
      <section class="sec wide"><h3>Latest owner reports</h3><p class="how">The newest complaints, in owners' own words (unverified, shortened).</p>
        ${(c.recent_complaints || []).slice(0, 4).map((k) => `<blockquote class="voice"><small>${esc(k.filed)} · ${esc(lower(k.components.join(", ")))}${k.crash ? " · crash" : ""}${k.fire ? " · fire" : ""}</small>${esc(k.summary)}</blockquote>`).join("") || "<p class='note'>No complaints on file.</p>"}</section>
    </div>
    <div class="vincheck"><p><b>Before you buy:</b> recalls are listed by model year. To see whether this exact car still has one open, check its VIN on NHTSA's site.</p>
      <a href="https://www.nhtsa.gov/recalls" target="_blank" rel="noopener">Check a VIN at nhtsa.gov</a></div>
  </div>`;

  $("cmp-btn").onclick = () => toggleCompare(slug);
  $("car").querySelectorAll(".ybar").forEach((b) => (b.onclick = () => { go(b.dataset.slug); track("year-bar", b.dataset.slug); }));
  const mode = $("car").querySelector("[data-mode]");
  if (mode) mode.onclick = () => { yearMode = mode.dataset.mode; showCar(slug); };
  track("car", slug);
}

// ---------- compare ----------
function saveCompare() { try { localStorage.setItem("cbrc-compare", JSON.stringify(compare)); } catch {} }
function current() { const s = PAGE_SLUG || location.hash.slice(1); return bySlug[s] ? s : ""; }
function toggleCompare(slug) {
  compare = compare.includes(slug) ? compare.filter((s) => s !== slug) : [...compare, slug].slice(-3);
  saveCompare(); renderCompare(); showCar(slug); track("compare", String(compare.length));
}
async function renderCompare() {
  compare = compare.filter((s) => bySlug[s]);
  $("compare-wrap").hidden = !compare.length;
  const tray = $("tray");
  tray.hidden = !compare.length || innerWidth > 820;
  tray.innerHTML = `<span>${compare.length} of 3 cars in compare</span><a href="#compare-wrap">View</a>`;
  if (!compare.length) return;
  const cars = await Promise.all(compare.map(getCar));
  const row = (label, f) => `<tr><th scope="row">${label}</th>${cars.map((c) => `<td>${f(c)}</td>`).join("")}</tr>`;
  const bestMpg = (c) => { const m = c.fuel.filter((f) => f.mpg_combined).map((f) => f.mpg_combined); return m.length ? Math.max(...m) + (c.fuel.every((f) => f.electric) ? " MPGe" : " mpg") : "–"; };
  $("compare").innerHTML = `<thead><tr><th></th>${cars.map((c) => `<th><a href="${carLink(c.slug)}">${esc(title(c))}</a><button class="x" data-x="${c.slug}" type="button" aria-label="Remove ${esc(title(c))}">✕</button></th>`).join("")}</tr></thead><tbody>` +
    row("Recalls", (c) => c.recalls.length) +
    row("Park-it or park-outside recalls", (c) => c.recalls.filter((r) => r.park_it || r.park_outside).length) +
    row("Owner complaints", (c) => n(c.complaints.total)) +
    row("…in its first 3 years", (c) => n(c.complaints.first_3_years)) +
    row("Complaints citing a crash", (c) => n(c.complaints.crashes)) +
    row("Complaints citing a fire", (c) => n(c.complaints.fires)) +
    row("Most-named problem area", (c) => esc(lower((c.complaints.top_components[0] || ["–"])[0]))) +
    row("Best overall crash rating", (c) => { const b = Math.max(0, ...c.ratings.map((r) => r.overall || 0)); return b ? b + " of 5" : "–"; }) +
    row("Best EPA combined", bestMpg) +
    row("Lowest EPA fuel cost / yr", (c) => { const a = c.fuel.filter((f) => f.annual_fuel_cost).map((f) => f.annual_fuel_cost); return a.length ? "$" + n(Math.min(...a)) : "–"; }) +
    "</tbody>";
  $("compare").querySelectorAll("[data-x]").forEach((b) => (b.onclick = () => {
    compare = compare.filter((s) => s !== b.dataset.x); saveCompare(); renderCompare(); if (current()) showCar(current());
  }));
}

// ---------- recent recalls ----------
function renderRecent() {
  if (!recent || !recent.recalls.length) { $("recent").hidden = true; return; }
  const fresh = recent.recalls.filter((r) => r.new).length;
  $("recent-sub").textContent = `Recalls NHTSA received in the last ${Math.round(recent.days / 30)} months for cars in this build${fresh ? `; ${fresh} new since last week` : ""}.`;
  $("recent-list").innerHTML = recent.recalls.slice(0, 12).map((r) => `<div class="rc">
    ${r.new ? '<span class="new">New this week</span>' : ""}${r.park_it ? '<span class="flag">Park it</span> ' : ""}<b>${esc(r.component)}</b>
    <small>${esc(r.campaign)} · ${esc(r.date)}</small><p>${esc(r.summary)}</p>
    <div class="cars">${r.cars.filter((s) => bySlug[s]).map((s) => `<a href="${carLink(s)}">${esc(title(bySlug[s]))}</a>`).join(", ")}</div></div>`).join("");
}

// ---------- the full list ----------
const COLS = [
  ["car", "Car", null], ["recalls", "Recalls", "n"], ["park_it", "Park it", "n"], ["complaints", "Complaints", "n"],
  ["first_3_years", "First 3 yrs", "n"], ["crashes", "Crash", "n"], ["fires", "Fire", "n"],
  ["best_overall_stars", "Crash test", "n"], ["best_mpg", "Best mpg", "n"],
];
let sortKey = "complaints", sortDir = -1, showAll = false;
const SHOW = 40;
function renderAll() {
  const mk = $("f-make").value, ty = $("f-type").value, yr = $("f-years").value;
  const [y0, y1] = yr ? yr.split("-").map(Number) : [0, 9999];
  const rows = index.filter((c) => (!mk || c.make === mk) && (!ty || (ty === "ev" ? c.electric : c.type === ty)) && c.year >= y0 && c.year <= y1);
  rows.sort((a, b) => {
    if (sortKey === "car") return sortDir * `${a.make} ${a.model} ${a.year}`.localeCompare(`${b.make} ${b.model} ${b.year}`);
    const va = a[sortKey], vb = b[sortKey];
    if (va == null && vb == null) return 0;
    if (va == null) return 1;
    if (vb == null) return -1;
    return sortDir * (va - vb);
  });
  $("all-sub").textContent = `${rows.length} of ${index.length} cars`;
  $("all-table").innerHTML = `<thead><tr>${COLS.map(([k, label, cls]) => `<th${cls ? ` class="${cls}"` : ""} data-k="${k}"${k === sortKey ? ` aria-sort="${sortDir < 0 ? "descending" : "ascending"}"` : ""} tabindex="0">${label}</th>`).join("")}</tr></thead><tbody>` +
    rows.slice(0, showAll ? rows.length : SHOW).map((c) => `<tr><td><a href="${carLink(c.slug)}">${esc(title(c))}</a></td><td class="n">${c.recalls}</td><td class="n${c.park_it ? " rust" : ""}">${c.park_it || ""}</td>
      <td class="n">${n(c.complaints)}</td><td class="n">${n(c.first_3_years)}</td><td class="n">${n(c.crashes)}</td><td class="n">${n(c.fires)}</td>
      <td class="n">${c.best_overall_stars ? c.best_overall_stars + "★" : "–"}</td><td class="n">${c.best_mpg ? n(c.best_mpg) + (c.electric ? "e" : "") : "–"}</td></tr>`).join("") +
    (rows.length > SHOW && !showAll ? `<tr><td colspan="${COLS.length}"><button class="textbtn" id="show-all" type="button">Show all ${rows.length} cars</button></td></tr>` : "") + "</tbody>";
  const more = $("show-all"); if (more) more.onclick = () => { showAll = true; renderAll(); };
  $("all-table").querySelectorAll("th[data-k]").forEach((th) => {
    const act = () => { const k = th.dataset.k; sortDir = k === sortKey ? -sortDir : k === "car" ? 1 : -1; sortKey = k; renderAll(); track("sort", k); };
    th.onclick = act; th.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); act(); } };
  });
}

// ---------- start ----------
async function load() {
  const data = await getJSON("data/index.json");
  index = data.cars; bySlug = Object.fromEntries(index.map((c) => [c.slug, c]));
  $("meta").textContent = `${index.length} cars · NHTSA + EPA data pulled ${data.built}`;
  $("cars").innerHTML = index.map((c) => `<option value="${esc(title(c))}">`).join("");
  fill($("f-make"), ["", ...uniq(index.map((c) => c.make)).sort()], "");
  $("f-make").options[0].textContent = "All makes";
  const start = PAGE_SLUG || location.hash.slice(1);
  if (bySlug[start]) go(start); else syncPickers();
  renderAll(); renderCompare();
  getJSON("data/recent.json").then((r) => { recent = r; renderRecent(); }).catch(() => ($("recent").hidden = true));
}

["make", "model", "year"].forEach((id) => $(id).addEventListener("change", () => { syncPickers(); const c = picked(); if (c) go(c.slug); }));
$("find").addEventListener("submit", onFind);
$("q").addEventListener("input", () => { const hit = index.find((c) => title(c) === $("q").value); if (hit) { go(hit.slug); $("find-msg").textContent = ""; } });
$("compare-clear").addEventListener("click", () => { compare = []; saveCompare(); renderCompare(); if (current()) showCar(current()); });
["f-make", "f-type", "f-years"].forEach((id) => $(id).addEventListener("change", renderAll));
addEventListener("hashchange", () => { const s = location.hash.slice(1); if (bySlug[s]) { syncPickers(bySlug[s]); showCar(s); $("car").scrollIntoView({ block: "start" }); } });
addEventListener("resize", () => { $("tray").hidden = !compare.length || innerWidth > 820; });
load().catch((e) => { $("meta").textContent = "Could not load data: " + e.message; });
