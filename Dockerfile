# syntax=docker/dockerfile:1

# ---- resolve: the source and an empty virtual environment ----------------------
# Only scripts/lock.sh uses this stage, to regenerate the lock files.
FROM python:3.12-slim AS resolve
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PATH="/opt/venv/bin:$PATH"
RUN python -m venv /opt/venv
WORKDIR /src
COPY pyproject.toml ./
COPY app ./app

# ---- base: resolve plus the locked dependencies --------------------------------
# Dependencies come from the lock file, so a build today equals a build next month.
# To upgrade them, run scripts/lock.sh and review the diff.
FROM resolve AS base
COPY requirements.txt requirements-dev.txt ./
RUN pip install -r requirements.txt

# ---- dev: base plus the test and lint tools ------------------------------------
# Used only by `docker compose run --rm test`. Never deployed.
FROM base AS dev
RUN pip install -r requirements-dev.txt && pip install --no-deps --editable .
CMD ["pytest", "-q"]

# ---- runtime: the application on top of the locked dependencies ----------------
FROM base AS runtime
RUN pip install --no-deps .
# The client's data pack is read at start-up: policies, the order export, sample events.
COPY data /data
RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin svc
USER svc
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import sys,urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
