# Changelog

All notable changes to Damready are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and Damready uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). Each release is a
`vX.Y.Z` git tag. Builds are numbered by CI run and report their version, build
number and commit in the page footer and at `/healthz`.

## [Unreleased]

## [1.1.0] - 2026-12-12

### Fixed

- **Wisconsin emergency levels were numbered the wrong way round.** The Wisconsin DNR template numbers its
  levels with Level 1 as *failure imminent or has happened* and Level 3 as an *unusual incident*; Damready
  1.0 used FEMA's numbering, so a Wisconsin plan's "Level 1" meant the least severe event. Wisconsin plans now
  print Level 1 for a dam failure, as the state's template does.
- Re-running the Release workflow by hand for an existing tag now tests, builds and labels the tag's commit
  instead of the branch it was started from.

### Changed

- **Wisconsin and Rhode Island templates verified against the official PDFs** (Wisconsin DNR, revised March
  2026; RIEMA/RIDEM, revised April 2025). Each now follows its state's section order, numbering and
  headings, emergency level names, guidance table (row by row), signatories, appendices and forms: Wisconsin
  from I. Location Map and II. Concurrence to the dam failure shadow map on the last page; Rhode Island from
  the Distribution list through Sections 1 to 7 and Appendices A to O.
- Both states now require the exercise their template asks for (a tabletop with emergency management at
  least every five years) instead of FEMA's annual drill; the readiness check follows each template's rules.
- Rhode Island's rule citation is now R.I. Gen. Laws ch. 46-19 and the RIDEM Rules and Regulations for Dam
  Safety, as in its template.
- Emergency levels are stored by severity (`nonfailure`, `potential`, `imminent`) rather than as `L1`-`L3`.
  A migration converts existing plans; flowchart URLs now end in the severity code.
- GitHub Actions updated: setup-python 7, upload-artifact 7, download-artifact 8, docker/build-push-action 7,
  setup-qemu-action 4, login-action 4 and metadata-action 6.

### Added

- The 24-hour and agency numbers printed in each state's template (for example the Wisconsin State Emergency
  Hotline and DNR Duty Officer, the RIEMA hotline and RIDEM Dam Safety), shown on the Contacts page with a
  one-click "Add these to my contacts".
- Template features for faithful state layouts: subsections, per-section block options, fill-in forms
  (communication log, contact checklist, event log, situation report, equipment, annual review checklist),
  glossary and acronyms, location map, affected-properties appendix with a critical-facility column,
  preventive actions, signatories and state dam ID labels. Documented in `docs/state-templates.md`.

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

[Unreleased]: https://github.com/lobojoel2003/Damready/compare/v1.1.0...HEAD
[1.1.0]: https://github.com/lobojoel2003/Damready/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/lobojoel2003/Damready/releases/tag/v1.0.0
