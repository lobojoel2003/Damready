# syntax=docker/dockerfile:1.7
# Damready production image: Django + GeoDjango (GDAL/GEOS/PROJ) + WeasyPrint.
ARG PYTHON_VERSION=3.13

FROM python:${PYTHON_VERSION}-slim-trixie AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
COPY requirements.txt /tmp/requirements.txt
RUN pip install --upgrade pip && pip install -r /tmp/requirements.txt

FROM python:${PYTHON_VERSION}-slim-trixie AS runtime
ARG DAMREADY_VERSION=dev
ARG DAMREADY_BUILD=""
ARG DAMREADY_COMMIT=""
ARG DAMREADY_BUILT_AT=""
LABEL org.opencontainers.image.title="Damready" \
      org.opencontainers.image.description="Emergency action plans for small dam owners" \
      org.opencontainers.image.source="https://github.com/lobojoel2003/Damready" \
      org.opencontainers.image.licenses="AGPL-3.0-or-later" \
      org.opencontainers.image.version="${DAMREADY_VERSION}" \
      org.opencontainers.image.revision="${DAMREADY_COMMIT}" \
      org.opencontainers.image.created="${DAMREADY_BUILT_AT}"

# GDAL pulls in GEOS and PROJ; Pango and fonts are for WeasyPrint.
RUN apt-get update \
 && apt-get install -y --no-install-recommends gdal-bin libpango-1.0-0 libpangoft2-1.0-0 fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --system --uid 10001 --create-home --home-dir /home/damready damready

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=damready.settings \
    DAMREADY_STATIC_ROOT=/app/staticfiles \
    DAMREADY_MEDIA_ROOT=/data/media \
    DAMREADY_TILE_CACHE_DIR=/data/tile-cache \
    DAMREADY_BUILD=${DAMREADY_BUILD} \
    DAMREADY_COMMIT=${DAMREADY_COMMIT} \
    DAMREADY_BUILT_AT=${DAMREADY_BUILT_AT}

COPY --from=build /opt/venv /opt/venv
WORKDIR /app
COPY --chown=damready:damready . /app
RUN DAMREADY_SECRET_KEY=build-only python manage.py collectstatic --noinput \
 && mkdir -p /data/media /data/tile-cache && chown -R damready:damready /data /app/staticfiles \
 && chmod +x /app/docker/entrypoint.sh

USER damready
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4)"
ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["gunicorn", "damready.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "120", "--access-logfile", "-"]
