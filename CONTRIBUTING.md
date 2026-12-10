# Contributing to Damready

Thank you for helping small dam owners keep people downstream safe.

## Ground rules

- Never put real people's names, phone numbers or addresses in issues, tests, fixtures or screenshots.
  The demo data uses fictional names and `555-01xx` numbers, which are reserved for fiction.
- Template corrections need a link to the official state source.

## Setup

See "Local development" in the [README](README.md). In short: PostGIS, GDAL and Pango, then
`pip install -r requirements-dev.txt`, `python manage.py migrate` and `python manage.py seed_demo`.

## Checks

```bash
make lint
```

```bash
make test
```

The test suite needs a PostGIS database (`DATABASE_URL`). Coverage must stay at or above 85%. If you
change templates or the documents app, also run `make pdfs` and look at the result.

## Pull requests

- Keep changes focused, add tests, and add a line under **Unreleased** in [CHANGELOG.md](CHANGELOG.md).
- CI must pass: lint, tests on Python 3.12 and 3.13, the migration check and the Docker smoke test.

## Releasing (maintainers)

1. `python scripts/bump_version.py patch|minor|major` updates `damready/__init__.py` and moves the
   Unreleased notes under the new version in `CHANGELOG.md`.
2. Commit (`Release vX.Y.Z`), then `git tag -a vX.Y.Z -m "vX.Y.Z"` and `git push --follow-tags`.
3. The Release workflow verifies the tag against the version and changelog, runs CI, publishes
   `ghcr.io/lobojoel2003/damready:X.Y.Z` (plus `X.Y`, `X` and `latest`) and creates the GitHub release with
   the changelog notes, the demo PDFs and checksums.

Versions follow [Semantic Versioning](https://semver.org/): a new state template or feature is a minor
release; a fix is a patch; anything that needs owners to change their data or configuration is a major one.
