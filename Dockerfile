# syntax=docker/dockerfile:1.7
# Judgeroom production image: Django + gunicorn, static files served by WhiteNoise.

ARG PYTHON_VERSION=3.13

FROM python:${PYTHON_VERSION}-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY judgeroom ./judgeroom
RUN python -m venv /venv && /venv/bin/pip install --upgrade pip && /venv/bin/pip install .

FROM python:${PYTHON_VERSION}-slim AS runtime
ARG VERSION=dev
ARG BUILD_NUMBER=""
ARG GIT_SHA=""
ARG BUILD_DATE=""
LABEL org.opencontainers.image.title="Judgeroom" \
      org.opencontainers.image.description="Science fair registration, safety review and judging" \
      org.opencontainers.image.licenses="AGPL-3.0-or-later" \
      org.opencontainers.image.source="https://github.com/lobojoel2003/Judgeroom" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${GIT_SHA}" \
      org.opencontainers.image.created="${BUILD_DATE}"
ENV PATH="/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=judgeroom.settings \
    JUDGEROOM_STATIC_ROOT=/app/staticfiles \
    JUDGEROOM_MEDIA_ROOT=/data/media \
    DATABASE_URL=sqlite:////data/judgeroom.sqlite3 \
    JUDGEROOM_BUILD_NUMBER=${BUILD_NUMBER} \
    JUDGEROOM_GIT_SHA=${GIT_SHA} \
    JUDGEROOM_BUILD_DATE=${BUILD_DATE} \
    PORT=8000
RUN groupadd --system judgeroom && useradd --system --gid judgeroom --home /app judgeroom \
    && mkdir -p /app /data/media && chown -R judgeroom:judgeroom /app /data
WORKDIR /app
COPY --from=build /venv /venv
COPY manage.py ./
COPY docker/entrypoint.sh /usr/local/bin/judgeroom-entrypoint
RUN chmod +x /usr/local/bin/judgeroom-entrypoint \
    && JUDGEROOM_ALLOW_INSECURE_KEY=1 python manage.py collectstatic --noinput -v0 \
    && chown -R judgeroom:judgeroom /app/staticfiles
USER judgeroom
VOLUME ["/data/media"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/healthz', timeout=4)" || exit 1
ENTRYPOINT ["judgeroom-entrypoint"]
CMD ["sh", "-c", "gunicorn judgeroom.wsgi:application --bind 0.0.0.0:${PORT} --workers ${GUNICORN_WORKERS:-3} --timeout 60 --access-logfile -"]
