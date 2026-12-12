<p align="center">
  <img src="damready/static/img/logo.svg" width="96" height="96" alt="Damready logo">
</p>

<h1 align="center">Damready</h1>

<p align="center"><strong>Emergency action plans for small dam owners: written once, kept ready every year.</strong></p>

<p align="center">
  <a href="https://github.com/lobojoel2003/Damready/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/lobojoel2003/Damready/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://github.com/lobojoel2003/Damready/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/lobojoel2003/Damready?sort=semver"></a>
  <a href="https://github.com/lobojoel2003/Damready/pkgs/container/damready"><img alt="Container image" src="https://img.shields.io/badge/ghcr.io-damready-1f5fa8?logo=docker&logoColor=white"></a>
  <a href="LICENSE"><img alt="License: AGPL v3" src="https://img.shields.io/badge/license-AGPL--3.0-13294b"></a>
  <img alt="Python 3.12 | 3.13" src="https://img.shields.io/badge/python-3.12%20%7C%203.13-3776ab?logo=python&logoColor=white">
  <img alt="Django 5.2 LTS" src="https://img.shields.io/badge/django-5.2%20LTS-0c4b33?logo=django&logoColor=white">
  <img alt="PostGIS" src="https://img.shields.io/badge/PostGIS-3.4-336791?logo=postgresql&logoColor=white">
</p>

<p align="center"><img src="docs/images/landing.jpg" alt="Damready home page" width="900"></p>

Many US dams belong to farmers, homeowner associations, camps and small towns. If a high-hazard dam fails,
people downstream can die, so states require an **Emergency Action Plan (EAP)**: who to call and in what
order, a map of what floods, and the steps for each emergency level. Small owners struggle to write one, and
plans go stale as phone numbers and officials change.

Damready ties the pieces together into a living plan:

1. **Pick your dam** from the National Inventory of Dams (NID). Location, size, hazard class and county fill in.
2. **Import the flood map** from DSS-WISE Lite and mark the homes, roads and crossings at risk.
3. **Drag your contacts** into a call-down flowchart for each emergency level.
4. **Print the plan in your state's format**, plus a one-page field card for the operator's truck.
5. **Keep it alive**: every year each contact is asked to confirm their number, the annual drill is
   scheduled and logged, and every revision is kept, which is what state inspectors check.

> [!IMPORTANT]
> Damready helps you write and maintain a plan; it does not replace your dam safety engineer or your
> state program. Have your plan reviewed by them. **If a dam is failing, call 911.**

## Contents

- [Why](#why)
- [Features](#features)
- [Quick start (Docker)](#quick-start-docker)
- [Local development](#local-development)
- [Loading real data](#loading-real-data)
- [State templates](#state-templates)
- [Yearly upkeep](#yearly-upkeep)
- [Configuration](#configuration)
- [Architecture](#architecture)
- [Versions, builds and releases](#versions-builds-and-releases)
- [CI/CD](#cicd)
- [Security and privacy](#security-and-privacy)
- [Contributing](#contributing) · [License](#license)

## Why

[ASCE's 2025 Report Card](https://www.infrastructurereportcard.org/dams/) counts more than 92,000 dams and
about 16,700 high-hazard dams in the US, and gives dams a **D+**. About 82% of state-regulated high-hazard
dams, more than 11,000, had an EAP in 2024, which leaves roughly 2,400 without one by that ratio. More than
2,500 high-hazard dams are in poor or unsatisfactory condition.

States publish fill-in templates, such as
[Wisconsin's](https://dnr.wisconsin.gov/sites/default/files/topic/Dams/documents/EAPTemplate.pdf) and
[Rhode Island's](https://riema.ri.gov/sites/g/files/xkgbur1196/files/2025-08/RIDEM_Dam%20EAP%20Template_Aug%202025.pdf)
from August 2025, and FEMA backs DSS-WISE Lite, a free web tool that maps dam-break flooding
([FEMA case studies](https://fema.gov/sites/default/files/documents/fema_dss-wise-lite-case-studies-summary.pdf)).
Nothing ties these into a living plan. Damready does.

## Features

### Every plan, at a glance

A readiness score per dam shows what is left to write and what needs doing this year.

<img src="docs/images/dashboard.png" alt="Dashboard listing dams with readiness scores and to-dos" width="900">

<img src="docs/images/plan-overview.png" alt="Plan overview with readiness checklist and emergency levels" width="900">

### Pick your dam from the National Inventory of Dams

Search by name, NID ID, county, river or owner. Choosing a dam copies its inventory values into your own
record and starts a draft plan in your state's template. "Refresh from NID" pulls later inventory updates
without touching the directions and description you wrote.

<img src="docs/images/find-dam.png" alt="Searching the National Inventory of Dams" width="900">

### Import the flood map and mark what is at risk

Upload the DSS-WISE Lite results package (`.zip`) or a `.kmz`, `.kml`, `.geojson` or `.gpkg` flood
boundary. Damready finds the boundary layer, reprojects it to WGS 84, merges it, and works out its area, how
far downstream it reaches and which counties it crosses. Then click to mark homes, campgrounds and schools,
and trace roads and crossings, each with people, flood arrival time, depth and who warns them.

<img src="docs/images/flood-map.png" alt="Flood map editor with numbered homes and roads at risk" width="900">

<sub>The basemap is the public-domain USGS National Map by default; it was not reachable when these
screenshots were taken, so the map shows the plain background Damready falls back to.</sub>

### Drag contacts into the call-down flowchart

One flowchart per emergency level. Drop a contact onto a box to have that person call them, or between boxes
to set the order. "Start from template" places your contacts by role; "Copy from Level 2" reuses a chart.
Everything also works from the keyboard. What you build is exactly what prints.

<img src="docs/images/flowchart-builder.png" alt="Drag-and-drop call-down flowchart builder" width="900">

### A plan in your state's format, and a card for the truck

The full plan follows the state's official template: its section order and numbering, headings, emergency
level names and numbering, guidance table, signatories, fill-in forms and appendices. A Wisconsin plan
starts with I. Location Map and II. Concurrence and ends with the dam failure shadow map; a Rhode Island
plan runs from the Distribution list through Sections 1 to 7 and Appendices A to O. Flowcharts print on
landscape pages, exactly as built.

<img src="docs/images/pdf-pages.png" alt="Pages of the generated Emergency Action Plan PDF" width="900">

<p><img src="docs/images/pdf-flowchart.png" alt="Wisconsin Level 1 (failure) notification flowchart page" width="49%"> <img src="docs/images/field-card.png" alt="One-page field card" width="49%"></p>

The **field card** fits every level's calls in order, the signs to look for, the first actions, the first
places the flood reaches and a map on a single page.

### Keep it current: confirmations, drills, reviews

<img src="docs/images/upkeep.png" alt="Upkeep page with contact confirmations, drills and annual reviews" width="900">

- Each contact gets a yearly email with a link to confirm or update their number. No account needed.
  Contacts without email are flagged for a phone call, which the owner records with one click.
- The annual drill and the five-yearly tabletop exercise are scheduled automatically when a plan is
  published, with reminders 30, 7 and 1 days ahead and when overdue.
- Exercise log, annual review record, contact verification record, plan holders and a record of revisions
  (with a stored PDF of every published revision) all print in the plan's appendices.

<img src="docs/images/contacts.png" alt="Contact directory" width="900">

## Quick start (Docker)

Requirements: Docker with Compose.

```bash
git clone https://github.com/lobojoel2003/Damready.git && cd Damready
```

```bash
cp .env.example .env
```

Edit `.env`: set `DAMREADY_SECRET_KEY`, `DAMREADY_ALLOWED_HOSTS` and `DAMREADY_SITE_URL`. For a quick
local try without HTTPS also set `DAMREADY_SSL_REDIRECT=0` and `DAMREADY_SECURE_COOKIES=0`.

```bash
docker compose up -d
```

```bash
docker compose exec web python manage.py createsuperuser
```

Open <http://localhost:8000>. To explore with a complete **fictional** plan (Willow Creek Dam), load the demo
and sign in as `demo` / `damready-demo`:

```bash
docker compose exec web python manage.py seed_demo
```

Compose uses the published image `ghcr.io/lobojoel2003/damready:latest`; pin a release such as
`DAMREADY_IMAGE=ghcr.io/lobojoel2003/damready:1.1.0` in `.env`, or build from source with
`docker compose build`. The `upkeep` service runs the daily upkeep job. See
[docs/deployment.md](docs/deployment.md) for HTTPS, email, backups and upgrades.

## Local development

You need Python 3.12+, PostgreSQL with PostGIS, GDAL/GEOS/PROJ, and Pango (for WeasyPrint).

```bash
sudo apt-get install -y postgresql postgis gdal-bin libpango-1.0-0 libpangoft2-1.0-0 fonts-dejavu-core
```

On macOS: `brew install postgresql postgis gdal pango`, and set `GDAL_LIBRARY_PATH` / `GEOS_LIBRARY_PATH`
if GeoDjango cannot find the libraries.

```bash
createdb damready && psql damready -c "CREATE EXTENSION postgis;"
```

```bash
python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt
```

```bash
export DAMREADY_DEBUG=1 DATABASE_URL=postgis://localhost/damready
```

```bash
python manage.py migrate && python manage.py seed_demo && python manage.py runserver
```

Common tasks are in the [Makefile](Makefile): `make test`, `make lint`, `make format`, `make demo`,
`make pdfs` (writes the demo PDFs to `build/`) and `make screenshots` (regenerates the images in this README
with Playwright).

## Loading real data

| What | Command | Notes |
| --- | --- | --- |
| National Inventory of Dams | `python manage.py import_nid --download` or `import_nid nid.csv` | Use `--state WI` (repeatable) to load only some states. Re-running updates rows in place. The download URL is `DAMREADY_NID_CSV_URL`. |
| County boundaries | `python manage.py load_counties cb_2024_us_county_500k.zip` | Any Census cartographic boundary county file (zip, shapefile or GeoJSON). Used to name the downstream counties. |
| Flood maps | Upload in the app (Flood map tab) | DSS-WISE Lite results `.zip`, or `.kmz`, `.kml`, `.geojson`, `.gpkg`. Raster grids in the package are ignored. |

The NID importer matches columns by name, accepting both the current headers (`NID ID`, `Dam Name`,
`Hazard Potential Classification`, ...) and the legacy ones (`NIDID`, `DAM_NAME`, `HAZARD` with `H/S/L`
codes), and skips any title line above the header. A fictional sample is in
[`damready/dams/fixtures/nid_sample.csv`](damready/dams/fixtures/nid_sample.csv).

## State templates

State formats are **data, not code**. Each file in
[`damready/plans/state_templates/`](damready/plans/state_templates) sets a jurisdiction's section order,
numbering and headings, emergency level names, the guidance table for deciding the level, responsibilities and
signatories, fill-in forms, the state's own emergency numbers, starter call-down trees, and upkeep rules
(contact verification interval, exercise frequency). A state file can `extends: FEMA` and override only what
differs. Every file is validated by the test suite.

| Code | Template | Follows | Status |
| --- | --- | --- | --- |
| `FEMA` | Generic | FEMA P-64, Emergency Action Planning for Dams (2013) | Guidance |
| `WI` | Wisconsin (DNR) | [Wisconsin DNR EAP template](https://dnr.wisconsin.gov/sites/default/files/topic/Dams/documents/EAPTemplate.pdf), revised March 2026 | Verified 2026-12-12 |
| `RI` | Rhode Island (RIEMA/RIDEM) | [RIEMA/RIDEM Dam EAP template](https://riema.ri.gov/sites/g/files/xkgbur1196/files/2025-08/RIDEM_Dam%20EAP%20Template_Aug%202025.pdf), revised April 2025 | Verified 2026-12-12 |

The Wisconsin and Rhode Island files were checked page by page against the official PDFs: section order and
headings, emergency level names, the guidance tables row by row, signatories, forms, appendices and the
24-hour agency numbers the templates print. Owners can add those numbers to their contacts with one click.
Personal phone numbers of named state staff in the templates are deliberately not copied.

> [!IMPORTANT]
> **States number their emergency levels differently.** In Wisconsin, *Level 1* means the dam is failing;
> in Rhode Island and in FEMA's guidance, *Level 1* is the least severe. Damready stores each level by its
> severity (`nonfailure`, `potential`, `imminent`), never by its number, so a plan keeps its meaning when its
> template changes, and every flowchart, PDF and field card shows the numbering of the plan's own state.

New states and corrections are very welcome: see [docs/state-templates.md](docs/state-templates.md) and the
"State template" issue form.

## Yearly upkeep

`python manage.py damready_upkeep` is idempotent and meant to run once a day (the `upkeep` service in
docker-compose, cron, or a systemd timer). For every **published** plan it:

- emails a confirmation link to each contact whose details were last confirmed more than
  `DAMREADY_CONTACT_CONFIRM_DAYS` ago (default 365), and lists contacts without email for a phone call;
- expires unanswered links after 60 days and asks again;
- schedules the exercises the state template requires (default: a drill every year, a tabletop exercise every
  five years; a bigger exercise counts for a smaller one);
- emails plan editors before each exercise (`DAMREADY_DRILL_REMINDER_DAYS`, default 30, 7 and 1 days) and when
  one is overdue.

Use `--dry-run` to see what is due without sending anything.

## Configuration

All settings come from environment variables; [.env.example](.env.example) lists them with defaults.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DAMREADY_SECRET_KEY` | (required) | Django secret key. |
| `DATABASE_URL` | `postgis://damready:damready@localhost:5432/damready` | PostGIS database. |
| `DAMREADY_ALLOWED_HOSTS` | `localhost,127.0.0.1,[::1]` | Hostnames served. |
| `DAMREADY_CSRF_TRUSTED_ORIGINS` | empty | Full HTTPS origins, e.g. `https://damready.example.org`. |
| `DAMREADY_SITE_URL` | `http://localhost:8000` | Base URL for links in emails. |
| `DAMREADY_DEBUG` | `0` | Development mode. Never in production. |
| `DAMREADY_SSL_REDIRECT` / `DAMREADY_SECURE_COOKIES` | `1` | HTTPS redirect and secure cookies (production). |
| `DAMREADY_HSTS_SECONDS` | `0` | Set once HTTPS works everywhere. |
| `DAMREADY_EMAIL_HOST`, `_PORT`, `_USER`, `_PASSWORD`, `_USE_TLS` | empty | SMTP. Without a host, emails go to the log. |
| `DAMREADY_FROM_EMAIL` | `Damready <no-reply@localhost>` | Sender address. |
| `DAMREADY_BASEMAP_URL` | USGS National Map topo tiles | XYZ tile URL for the web map and PDF maps. |
| `DAMREADY_BASEMAP_ATTRIBUTION` | `USGS The National Map` | Attribution shown on maps. |
| `DAMREADY_PDF_BASEMAP` | `1` | Fetch tiles for PDF maps (set `0` on air-gapped servers). |
| `DAMREADY_NID_CSV_URL` | NID national CSV | Used by `import_nid --download`. |
| `DAMREADY_CONTACT_CONFIRM_DAYS` | `365` | How often contacts confirm. |
| `DAMREADY_CONTACT_RESEND_DAYS` | `14` | Wait before asking again. |
| `DAMREADY_DRILL_REMINDER_DAYS` | `30,7,1` | Exercise reminder schedule. |
| `DAMREADY_TIME_ZONE` | `America/Chicago` | Time zone for dates. |
| `DAMREADY_MAX_UPLOAD_MB` | `200` | Largest flood map upload. |
| `DAMREADY_MIGRATE` | `1` | Container runs migrations on start. |

## Architecture

```mermaid
flowchart LR
  NID[(NID CSV)] -->|import_nid| Dams
  Census[(County boundaries)] -->|load_counties| Dams
  DSS[DSS-WISE Lite results] -->|upload| Inundation
  subgraph Django + PostGIS
    Dams[dams: NIDDam, Dam, County]
    Plans[plans: EAP, Contact, CallTreeNode, revisions]
    Inundation[inundation: flood boundary, at-risk places]
    Upkeep[upkeep: confirmations, exercises, reviews]
    Docs[documents: flowchart SVG, static map, WeasyPrint]
    Templates[(state_templates/*.yaml)]
  end
  Templates --> Plans
  Dams --> Plans --> Docs
  Inundation --> Docs
  Upkeep --> Docs
  Docs --> PDF[Full plan PDF and field card]
  Upkeep -->|daily job| Email[Confirmation links and reminders]
  Browser[MapLibre map, drag-and-drop builder] <--> Plans
  Browser <--> Inundation
```

- **Django 5.2 LTS + GeoDjango on PostGIS.** Spatial types for dam locations, flood boundaries and at-risk
  places; counties in the flood path come from a spatial intersection.
- **MapLibre GL JS** (vendored, BSD-3) for the map editor; numbered markers are HTML, so no font server is
  needed. **Vanilla JavaScript** for the flowchart builder, with no build step.
- **WeasyPrint** renders the plan and the field card from HTML/CSS. Flowcharts are SVG produced by the same
  code for the screen and the page; PDF maps are drawn with Pillow from basemap tiles (cached on disk) and fall
  back to a plain background when offline.
- **Access control**: every dam belongs to an organization; members are admins, editors or viewers.
  Objects outside your organizations return 404.

More detail in [docs/architecture.md](docs/architecture.md).

## Versions, builds and releases

- **Semantic versioning.** The version lives in [`damready/__init__.py`](damready/__init__.py) and every
  release is an annotated tag `vX.Y.Z`. Changes are recorded in [CHANGELOG.md](CHANGELOG.md).
- **Build numbers.** CI injects the run number and commit into every image (`DAMREADY_BUILD`,
  `DAMREADY_COMMIT`). Each running instance shows them in the footer and at
  [`/healthz`](#configuration), for example `{"version": "1.1.0", "build": "42", "commit": "1a2b3c4..."}`.
- **Container tags.** `ghcr.io/lobojoel2003/damready:1.1.0`, `:1.1`, `:1` and `:latest`, for linux/amd64
  and linux/arm64, with SBOM and provenance attestations.
- **Cutting a release.**

  ```bash
  python scripts/bump_version.py minor
  ```

  Then commit, `git tag -a vX.Y.Z -m "vX.Y.Z"` and `git push --follow-tags`. The release workflow checks that
  the tag matches the version and the changelog, runs the full CI, publishes the image and creates the
  GitHub release with notes from the changelog and sample documents from the demo plan.

## CI/CD

| Workflow | When | What |
| --- | --- | --- |
| [CI](.github/workflows/ci.yml) | Push to `main`, pull requests | Ruff lint and format; tests on Python 3.12 and 3.13 against PostGIS with coverage (minimum 85%); migration check; demo PDFs as an artifact; Docker build and smoke test (migrate, health check, demo, PDF export). |
| [Release](.github/workflows/release.yml) | Tag `v*.*.*` | Verify tag, version and changelog; run CI; publish multi-arch image to GHCR; create the GitHub release with notes, sample PDFs and checksums. |
| [CodeQL](.github/workflows/codeql.yml) | Push, pull requests, weekly | Static analysis for Python and JavaScript. |
| [Dependabot](.github/dependabot.yml) | Weekly | Updates for pip, GitHub Actions and the Docker base image (Django stays on 5.2 LTS). |

## Security and privacy

A plan holds names and phone numbers of real people. Damready keeps each organization's data separate,
uses unguessable single-use links for contact confirmation, never puts contact details in URLs, runs as a
non-root user in the container, and sets secure cookies, HSTS (opt-in) and strict referrer and framing
policies in production. Please report vulnerabilities privately: see [SECURITY.md](SECURITY.md).

## Contributing

Contributions are welcome, especially **state templates** from people who know their state's EAP format.
See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, tests and the release process.

## License

Damready is free software under the [GNU Affero General Public License v3.0](LICENSE). If you run a modified
version as a service, you must offer its source to its users. MapLibre GL JS is included under its
BSD-3-Clause license ([`damready/static/vendor/maplibre-gl/LICENSE.txt`](damready/static/vendor/maplibre-gl/LICENSE.txt)).
