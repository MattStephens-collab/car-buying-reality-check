-- Analysis queries for data/cars.db (open it in DB Browser for SQLite -> Execute SQL).
-- The live site publishes the same database as data/cars.db.gz (unzip it first).

-- 1. Which cars have the most complaints? (raw counts, not adjusted for sales)
SELECT c.year, c.make, c.model, COUNT(*) AS complaints
FROM complaints k JOIN cars c USING (slug)
GROUP BY slug ORDER BY complaints DESC LIMIT 15;

-- 2. Fairer comparison: complaints in each car's first three years (filed by the end of model year + 2),
--    ranked within each model. Model years whose window hasn't ended are left out.
WITH early AS (
  SELECT c.slug, c.make, c.model, c.year,
         SUM(CASE WHEN CAST(substr(k.filed, 1, 4) AS INTEGER) <= c.year + 2 THEN 1 ELSE 0 END) AS first_3_years
  FROM cars c LEFT JOIN complaints k USING (slug)
  WHERE c.year + 2 < CAST(strftime('%Y', 'now') AS INTEGER)
  GROUP BY c.slug
)
SELECT make, model, year, first_3_years,
       RANK() OVER (PARTITION BY make, model ORDER BY first_3_years) AS rank_fewest
FROM early ORDER BY make, model, rank_fewest;

-- 3. The most common problem area for each car
WITH counts AS (
  SELECT slug, component, COUNT(*) AS n,
         ROW_NUMBER() OVER (PARTITION BY slug ORDER BY COUNT(*) DESC) AS rn
  FROM complaint_components GROUP BY slug, component
)
SELECT c.year, c.make, c.model, component AS top_problem, n
FROM counts JOIN cars c USING (slug) WHERE rn = 1 ORDER BY n DESC;

-- 4. How quickly do complaints arrive? Complaints filed per year after the model year
SELECT CAST(substr(k.filed, 1, 4) AS INTEGER) - c.year AS years_after_model_year,
       COUNT(*) AS complaints
FROM complaints k JOIN cars c USING (slug)
WHERE k.filed <> ''
GROUP BY years_after_model_year ORDER BY years_after_model_year;

-- 5. Park-it and park-outside recalls (the most serious kind)
SELECT c.year, c.make, c.model, r.campaign, r.date, r.component, r.park_it, r.park_outside
FROM recalls r JOIN cars c USING (slug)
WHERE r.park_it = 1 OR r.park_outside = 1 ORDER BY r.date DESC;

-- 6. Share of complaints that mention a crash or fire, by make (makes with 1,000+ complaints)
SELECT c.make, COUNT(*) AS complaints,
       ROUND(100.0 * SUM(k.crash) / COUNT(*), 1) AS pct_crash,
       ROUND(100.0 * SUM(k.fire) / COUNT(*), 1) AS pct_fire
FROM complaints k JOIN cars c USING (slug)
GROUP BY c.make HAVING COUNT(*) >= 1000 ORDER BY pct_crash DESC;

-- 7. Fuel economy range per car
SELECT c.year, c.make, c.model, MIN(f.mpg_combined) AS low_mpg, MAX(f.mpg_combined) AS high_mpg,
       MIN(f.annual_fuel_cost) AS lowest_epa_fuel_cost
FROM fuel f JOIN cars c USING (slug) GROUP BY f.slug ORDER BY high_mpg DESC;

-- 8. One recall campaign often covers several models. Biggest campaigns in the build:
SELECT campaign, MIN(date) AS date, MIN(component) AS component, COUNT(*) AS cars_covered
FROM recalls GROUP BY campaign ORDER BY cars_covered DESC LIMIT 15;

-- 9. Recalls that showed up since the last weekly run (needs two or more runs of history)
SELECT c.year, c.make, c.model, s.campaign, s.first_seen
FROM recall_seen s JOIN cars c USING (slug)
WHERE s.first_seen = (SELECT MAX(first_seen) FROM recall_seen)
  AND s.first_seen > (SELECT MIN(first_seen) FROM recall_seen)
ORDER BY c.make, c.model, c.year;
