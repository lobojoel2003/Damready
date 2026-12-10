# Deploying Damready

Damready is one container image plus PostgreSQL with PostGIS. The image runs migrations on start
(`DAMREADY_MIGRATE=1`), serves static files itself (WhiteNoise) and answers health checks at `/healthz`.

## Single server with Docker Compose

1. Install Docker and copy `docker-compose.yml` and `.env.example` to the server.
2. `cp .env.example .env` and set at least:
   - `DAMREADY_SECRET_KEY`: a long random string (`python -c "import secrets; print(secrets.token_urlsafe(50))"`).
   - `DAMREADY_ALLOWED_HOSTS` and `DAMREADY_CSRF_TRUSTED_ORIGINS`: your hostname, e.g. `damready.example.org`
     and `https://damready.example.org`.
   - `DAMREADY_SITE_URL`: `https://damready.example.org` (used in emailed links).
   - `POSTGRES_PASSWORD`.
   - SMTP settings (`DAMREADY_EMAIL_*`), so contact confirmations and drill reminders are delivered.
   - `DAMREADY_IMAGE=ghcr.io/lobojoel2003/damready:1.0.0` to pin a release.
3. `docker compose up -d`, then `docker compose exec web python manage.py createsuperuser`.
4. Load reference data: `docker compose exec web python manage.py import_nid --download --state WI` and,
   optionally, county boundaries with `load_counties` (copy the file into the `app-data` volume first).

## HTTPS

Put a TLS-terminating reverse proxy (Caddy, nginx, Traefik or a cloud load balancer) in front of port 8000
and forward `X-Forwarded-Proto`. Keep `DAMREADY_SSL_REDIRECT=1` and `DAMREADY_SECURE_COOKIES=1`. Once HTTPS
works for every subdomain you serve, set `DAMREADY_HSTS_SECONDS=31536000`.

A minimal Caddyfile:

```
damready.example.org {
    reverse_proxy localhost:8000
}
```

## The daily upkeep job

The `upkeep` service in `docker-compose.yml` runs `python manage.py damready_upkeep` once a day. Without
Compose, schedule it with cron:

```
15 6 * * * docker exec damready-web-1 python manage.py damready_upkeep
```

## Backups

Back up the database and the `/data` volume (uploaded flood maps and the PDF snapshots of published
revisions):

```bash
docker compose exec db pg_dump -U damready -Fc damready > damready-$(date +%F).dump
```

```bash
docker run --rm -v damready_app-data:/data -v "$PWD":/backup alpine tar czf /backup/damready-data-$(date +%F).tgz /data
```

## Upgrading

Read the [changelog](../CHANGELOG.md), back up, change `DAMREADY_IMAGE` to the new version, then
`docker compose pull && docker compose up -d`. Migrations run on start. Check the version and build at
`/healthz`.

## Container image

Images are published to GitHub Container Registry for linux/amd64 and linux/arm64:
`ghcr.io/lobojoel2003/damready:<version>`, `:<major>.<minor>`, `:<major>` and `:latest`. Each image carries
OCI labels (version, commit, build time), an SBOM and build provenance, and reports its build number at
`/healthz`. If a pull asks for credentials, the package's visibility is still private: an owner can make it
public under the repository's **Packages** settings.

## Without internet access

Set `DAMREADY_PDF_BASEMAP=0` (PDF maps are drawn on a plain background) and point
`DAMREADY_BASEMAP_URL` at an internal tile server if you have one. Load the NID from a downloaded CSV with
`import_nid path/to/nid.csv`.
