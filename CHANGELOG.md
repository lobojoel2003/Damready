# Changelog

All notable changes to Damready are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and Damready uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). Each release is a
`vX.Y.Z` git tag. Builds are numbered by CI run and report their version, build
number and commit in the page footer and at `/healthz`.

## [Unreleased]

### Changed

- GitHub Actions updated: setup-python 7, upload-artifact 7, download-artifact 8, docker/build-push-action 7,
  setup-qemu-action 4, login-action 4 and metadata-action 6.

### Fixed

- Re-running the Release workflow by hand for an existing tag now tests, builds and labels the tag's commit
  instead of the branch it was started from.

## [1.0.0] - 2026-12-10

First public release.

### Added

- **Pick your dam from the National Inventory of Dams.** `manage.py import_nid` loads the NID CSV
  (current and legacy column names, optional `--state` filter, `--download`). Owners search by name,
  NID ID, county, river or owner; location, size, hazard class and county fill in automatically.
- **Downstream counties** named from the flood map once Census county boundaries are loaded
  (`manage.py load_counties`).
- **Flood map import** from DSS-WISE Lite result packages (.zip of shapefiles/KML/GeoJSON) or a single
  .kmz/.kml/.geojson/.gpkg file, reprojected to WGS 84 and merged into one flood boundary. Area and reach
  are computed.
- **At-risk places**: mark homes, buildings, campgrounds and schools as points and roads as lines on a
  MapLibre map, with people, flood arrival time, depth and who warns them. Numbered in the order the flood
  reaches them, matching the printed map.
- **Drag-and-drop call-down flowcharts** for each emergency level, with calling order, notes, keyboard
  controls, "Start from template" (contacts placed by role) and copy between levels. The same SVG prints in
  the PDF.
- **State templates as data files** (`damready/plans/state_templates/*.yaml`): FEMA P-64 generic,
  Wisconsin (DNR) and Rhode Island (RIDEM). Templates set section order, headings, emergency level names,
  the detection table, responsibilities, starter flowcharts and upkeep rules, and are validated by the tests.
- **Full Emergency Action Plan PDF** (WeasyPrint) with cover, approval page, contents with page numbers,
  landscape flowcharts, detection table, call scripts, expected actions, termination, inundation map with
  at-risk table, maintenance schedule and appendices (contacts, plan holders, records, revisions).
- **One-page field card** for the operator's truck: calls in order with phone numbers for every level,
  signs to look for, actions, first places reached by the flood and a map.
- **Yearly upkeep**: `manage.py damready_upkeep` emails each contact a link to confirm or update their
  number, flags contacts without email for a phone call, schedules the annual drill and five-yearly tabletop
  exercise, and sends reminders 30, 7 and 1 days before and when overdue.
- **Inspector-ready records**: exercise log, annual review record, contact verification record, plan
  holders, and a record of revisions with a stored PDF snapshot of every published revision.
- Readiness checklist and score for each plan; organization accounts with admin, editor and viewer roles.
- Fictional demo (`manage.py seed_demo`) and `manage.py export_plan` for PDFs and flowchart SVGs.
- Docker image (non-root, health check, migrations on start), docker-compose with PostGIS and a daily
  upkeep service, `/healthz` endpoint reporting version, build number and commit.
- CI (Ruff, tests on Python 3.12 and 3.13 against PostGIS, coverage, Docker build and smoke test),
  CodeQL, Dependabot, and a tag-driven release workflow that publishes a multi-arch image to GHCR and a
  GitHub release with sample documents.

[Unreleased]: https://github.com/lobojoel2003/Damready/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/lobojoel2003/Damready/releases/tag/v1.0.0
