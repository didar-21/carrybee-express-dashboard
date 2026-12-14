# CarryBee Express · Logistics Operations Analytics Dashboard

An interactive Streamlit dashboard on PostgreSQL (Neon) for the CarryBee Express Ltd. Data Analyst assessment.
It answers the six SQL questions live against the database, and has seven pages for exploring delivery outcomes,
SLA compliance, cities, delivery men, individual orders and City Change cases.

> **Live app:** <https://carrybee.streamlit.app/>  
> **Assessment report (PDF):** [`docs/CarryBee_Assessment_Report.pdf`](docs/CarryBee_Assessment_Report.pdf)  
> **Repository:** <https://github.com/nullbugg/carrybee-express-dashboard>
>
> Deployed on Streamlit Community Cloud with a read-only Neon role. All 22 browser checks pass against the public app.

| Page | What it shows |
|---|---|
| Overview | 8 KPIs (count-up, share bars), outcome mix and SLA breach rate by route, status distribution (click to filter), daily orders, delivered vs returned, daily return ratio, pickup × delivery route matrix, weekly performance, recent orders |
| City Performance | Orders, outcomes, success / return / SLA-breach rates per delivery city, ranking table with rate bars, click-through city detail with its outcome mix and SLA breach bars |
| Delivery Man Performance | Top and lowest performers, return ratio and tenure scatter plots, Q5 flags (share of roster), searchable ranking table with rate bars |
| Order Analysis | 8 filters, outcome mix and SLA breach bars for the matching orders, searchable order table, per-order log timeline |
| City Change Analysis | Distinct City Change orders, final-status mix and SLA breach bars, reasons, aging vs SLA, order log view |
| SQL Assessment | Q1–Q6: question, assumptions, query (copy / edit / download), live result, interpretation, result-share bars (Q1, Q6) |
| Data Quality / About | Live integrity checks (pass / note / fail bar), missing values, duplicates, connection info, KPI definitions, methodology |

Every page supports CSV export of what it shows. Filters (closure date, delivery city, status) are shared across pages.
Dark and Light themes are available from the sidebar.

Motion and interaction are the same on every page (`assets/motion.css`, `assets/motion.js`): KPI numbers count up and land on the exact server value, cards and charts enter with a short stagger, and bars and numbers move from their previous value when a filter changes. Unrelated reruns replay nothing. Every progress bar is a real share of a real whole (num of den, clamped to 0–100 %, zero denominators drawn empty) and its tooltip states the count. Cards, buttons, inputs, tabs, meters and code blocks have hover and focus states. Plotly's own hover, zoom and selection are untouched. With `prefers-reduced-motion` nothing animates.

Every section that holds a graph (a chart, an outcome bar or progress meters) has an expand button in its top-right corner (`assets/section_expand.js` / `.css`; new sections get it automatically). It opens the whole section (title, description, every chart, legends, meters and notes) as a large centred panel over a dimmed, blurred dashboard. It is the live section itself, not a copy, so tooltips, zoom, pan, reset, legend toggles and click-to-filter work as on the page and the charts are redrawn at the panel size. Opening and closing send nothing to the server (no rerun). Close it with the × button, Esc or a click on the background, and the section goes back to its place on the page. Works in both themes and on phone screens. Check: `PYTHONUTF8=1 python tests/e2e_section_expand.py <app url>`.

## Key results (all computed live; see `docs/VALIDATION_REPORT.md`)

| Question | Answer |
|---|---|
| Q1 delivery success rate · daily avg return ratio · SLA breaches | 67.57 % · 28.55 % · 282 orders |
| Q2 customers with > 1 delivered order in the last 7 days | 23 |
| Q3 customers who received an order outside their registered city | 66 |
| Q4 top-3 delivery men per city (DENSE_RANK, ties kept) | 40 rows across 12 cities |
| Q5 delivery men with tenure > 30 days and return ratio > 20 % | 32 |
| Q6 City Change orders · of which returned | 111 · 26 |

Assumptions behind these numbers: [`docs/ASSUMPTIONS.md`](docs/ASSUMPTIONS.md).

## Project structure

```
app.py                      entry point: theme, navigation, sidebar
views/                      the seven pages (named views/ so Streamlit's legacy pages/ auto-routing stays off)
components/                 sidebar, header/cards, KPI tiles, filters, charts, tables
services/                   cached DB reads, order/city/rider/quality services, SQL assessment runner
utils/                      calculations (business rules), validators, formatting, theme
config/                     settings (env / secrets), database (read-only engine, error redaction)
database/                   schema.sql, import_data.py, audit.py, validation.sql, validate_kpis.py, readonly_role.sql
sql/                        q1 … q6 assessment queries
data/                       the four source workbooks (unchanged)
tests/                      pytest suites + browser interaction script
docs/                       audit report, assumptions, validation report
assets/                     logo and stylesheet
.streamlit/config.toml      native Dark and Light themes
```

## 1. Local setup

Requirements: Python 3.12+ (3.14 also tested), a PostgreSQL database (Neon, or local PostgreSQL 15+).

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
copy .env.example .env            # macOS/Linux: cp .env.example .env
```

## 2. Environment variables

`.env` (never committed) holds:

| Variable | Required | Meaning |
|---|---|---|
| `DATABASE_URL` | yes | `postgresql://<role>:<password>@<host>/<database>?sslmode=require` |
| `CACHE_TTL_SECONDS` | no | cache lifetime for DB reads (default 900) |
| `QUERY_TIMEOUT_MS` | no | per-statement timeout (default 15000) |
| `ALLOW_CUSTOM_SQL` | no | `true` lets users run *edited* SQL (still SELECT-only and read-only). Keep `false` in public |

`PGHOST` / `PGPORT` / `PGUSER` / `PGPASSWORD` / `PGDATABASE` also work when `DATABASE_URL` is not set.

## 3. Neon database setup

1. Sign in at <https://console.neon.tech> and create a project (any region close to you; PostgreSQL 16+).
2. **Dashboard → Connect**: copy the connection string for the owner role (it ends in `?sslmode=require`).
3. Paste it as `DATABASE_URL` in your local `.env`. Do not paste it anywhere else.

## 4. Audit and import the Excel files

```bash
python -m database.audit          # writes docs/AUDIT_REPORT.md; exits non-zero on blocking issues
python -m database.import_data    # creates schema + views, loads the 4 tables in one transaction, verifies
python -m database.validate_kpis  # writes docs/VALIDATION_REPORT.md (pandas vs SQL vs dashboard)
```

The importer validates the files first, loads `customers → delivery_men → orders → order_logs` with COPY in a single
transaction, then checks row counts, foreign keys and the order-facts view before committing. Running it again with the
same files does nothing; use `--replace` to reload, or `--check` to inspect without writing.

**Recommended for the public app:** create a read-only role and use *its* connection string in Streamlit Secrets
(see `database/readonly_role.sql`). The app already runs every query in a read-only transaction, but a read-only role
enforces it at the database too. Create that role with SQL, not in the Neon console: console-created roles join
`neon_superuser` and can create roles and databases regardless of grants.

## 5. Run and test locally

```bash
streamlit run app.py
python -m pytest                                   # 63 tests: rules, validators, SQL edge cases, SQL/pandas parity
python tests/e2e_interactions.py http://localhost:8501   # 22 browser checks (needs Microsoft Edge + playwright)
python tests/e2e_interactions.py https://carrybee.streamlit.app/~/+   # same checks on the live app (bare-app path)
```

The SQL tests create a temporary schema, load hand-built edge cases (exact 24 h boundary, window endpoints, duplicate
City Change logs, malformed address), run the real query files, then drop the schema.

## 6. Deploy (GitHub + Streamlit Community Cloud)

1. **GitHub** – create an empty repository, then from the project folder:
   ```bash
   git remote add origin https://github.com/<you>/carrybee-express-dashboard.git
   git push -u origin main
   ```
   `.env` and `.streamlit/secrets.toml` are git-ignored; check `git status` shows neither before pushing.
2. **Streamlit Community Cloud** – <https://share.streamlit.io> → **Create app** → *Deploy a public app from GitHub*:
   repository = yours, branch = `main`, main file = `app.py`. Under **Advanced settings** choose Python 3.12 and paste
   into **Secrets**:
   ```toml
   DATABASE_URL = "postgresql://carrybee_app:<password>@<endpoint>.neon.tech/<database>?sslmode=require"
   ```
3. Deploy, open the `*.streamlit.app` URL in a private window, and check: sidebar shows *Connected · Neon*, all seven
   pages load, the SQL Assessment answers match the table above, and Dark/Light both work.
4. Rebuild the report with the live links:
   `python docs/report/build_report.py --app-url <app url> --repo-url <repo url> --shots <screenshot folder>`

## 7. Troubleshooting

| Symptom | Fix |
|---|---|
| Sidebar: *Database unavailable* / "DATABASE_URL is not set" | Set `DATABASE_URL` in `.env` (local) or in the app's Secrets (cloud), then **Refresh data** |
| `password authentication failed` | Copy the connection string again from Neon (passwords are shown once); check the role name |
| `SSL connection is required` | Keep `?sslmode=require` at the end of the URL |
| First request after a while is slow | Neon suspends idle compute; the first query wakes it (a few seconds). The engine uses `pool_pre_ping` |
| "The orders table is empty" | Run `python -m database.import_data` against the same database |
| Importer: "Tables already contain data" | Data from different files is present; re-run with `--replace` |
| Data grids stay dark in Light mode | The browser blocked local storage; everything else still switches (see `docs/ASSUMPTIONS.md`) |
| `permission denied` on the public app | Re-run the GRANTs in `database/readonly_role.sql` after any re-import that recreated objects |
| Old numbers after re-import | Sidebar → **Refresh data** (clears the 15-minute cache) |
| Cloud app shows a `TypeError` right after a push | Fixed automatically: `app.py` reloads project modules whose files changed after a git pull. If it persists, reboot the app from the Streamlit Cloud menu |

## Security

* No credentials in source control: `.env`, `secrets.toml` are ignored; `.env.example` has placeholders only.
* All app queries use parameters where input is involved, run in `READ ONLY` transactions with a statement timeout.
* The SQL page runs only the six predefined queries unless `ALLOW_CUSTOM_SQL=true`; even then only a single SELECT is
  accepted (`services/sql_service.validate_select`).
* Error messages shown to users have connection strings, user names and hosts redacted (tested with a fake password).
* The dataset is fictitious; customer data shown is limited to the generated names and IDs.

## Technology

Python · Streamlit · pandas · NumPy · Plotly · PostgreSQL (Neon) · SQLAlchemy 2 · psycopg 3 · openpyxl · pytest ·
Playwright (tests only)
