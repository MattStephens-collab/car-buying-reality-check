# Setup: putting Car-Buying Reality Check online

About 10 minutes, all on github.com in a browser. Nothing to install. Claude does the code; you create the
repository, give Claude access, merge the pull request and switch on Pages, the same way as the Patch Priority Radar.

## 1. Create the repository (2 minutes)

1. Go to https://github.com/new
2. **Repository name:** `car-buying-reality-check`
3. **Public** (GitHub Pages is free for public repositories).
4. Tick **Add a README file** (this creates the `main` branch that the pull request goes into).
5. **Create repository**.

## 2. Give Claude access (2 minutes)

1. Go to https://github.com/apps/claude/installations/select_target and pick your account.
2. Under **Repository access**, keep **Only select repositories** and add `car-buying-reality-check`
   next to the ones already there. **Save**.
3. In the Claude project, open [Project settings](#project-settings/resources) and add the repository
   `MattStephens-collab/car-buying-reality-check`.
4. Tell Claude "repo is ready". Claude pushes the code to a branch and opens a pull request.

## 3. Merge and switch on the site (5 minutes)

1. Open the pull request Claude links, check the **Tests** check is green, and **Merge**.
2. In the repository: **Settings → Pages → Build and deployment → Source: GitHub Actions**.
3. **Actions → "Refresh data and deploy site" → Run workflow** (leave "Download fresh data" ticked).
   The first run downloads every car (about 20–40 minutes).
4. When it's green, the site is at https://mattstephens-collab.github.io/car-buying-reality-check/

After that it refreshes itself every Monday at 6 AM Eastern. Merging code changes redeploys in a few minutes
using last week's data. No API keys or secrets are needed.

## Optional: run it on your own computer

If you set up Python for the Patch Priority Radar, the same tools work here:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q
python -m carcheck.report 2017 Honda CR-V      # one car in the terminal (about 20 seconds)
python -m carcheck.report --vin YOURVIN       # your own car; the VIN is on your registration or insurance card
python -m carcheck.build                      # all 428 cars, about 30 minutes
python -m carcheck.pages
python -m http.server 8000 -d site            # open http://localhost:8000
```

Open `data\cars.db` in DB Browser for SQLite and run the queries in `sql\analysis.sql`. Query 2 (each model's
best and worst years, counted fairly) and query 4 (how quickly complaints arrive) make good interview stories.

## Troubleshooting

| What you see | Fix |
|---|---|
| A car is listed under "Failed" in the build log | NHTSA doesn't know that model name. Check the spelling at https://www.nhtsa.gov/recalls and fix `models.csv`. |
| "Fuel data unavailable this run" | FuelEconomy.gov was down for maintenance. The site keeps last week's fuel numbers; nothing to do. |
| `0 EPA configs` for one car only | EPA names it differently. Add a rule to `EPA_ALIASES` in `carcheck/names.py` and a test for it. |
| Deploy fails with "No artifacts named github-pages" | Run the workflow again from the Actions tab. |
| Site says "Could not load data" when run locally | Run `python -m http.server`, don't double-click `index.html`. |

## How to talk about it in an interview

- "Three agencies, three naming schemes. I built and unit-tested a matching step, and when I found it was missing
  every complaint for the 2022 Ram 1500, I traced it to the name source and switched to the names NHTSA actually files under."
- "Raw complaint counts are unfair to older cars, so instead of inventing a score I counted only each model year's
  first three years. Same data, honest comparison."
- "The pipeline is built to fail safely: a down source falls back to last week's data for that car, and the build
  refuses to publish if it lost more than 20% of the cars."
- "The SQLite database is carried between weekly runs by downloading it from the live site, so I get history
  (when each recall first appeared) without committing binaries to git."
