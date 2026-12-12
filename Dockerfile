# Public demo image: Streamlit UI + API in one process (see main.py), SQLite database baked in.
# Build the database first:  python ops/anonymize_db.py   (writes deploy/reviews.db, without reviewer names)
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

# TrueType fonts for the PDF export (pdf.py)
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-dejavu-core fonts-dejavu-extra \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Editable install: config.py finds the repo root relative to the package, so the code must stay in /app/src.
COPY pyproject.toml ./
COPY src ./src
RUN pip install -e .

COPY main.py ./
COPY config ./config
COPY data/fixtures ./data/fixtures
COPY data/raw/chain_ratings.json ./data/raw/chain_ratings.json
COPY deploy/reviews.db ./local/reviews.db
COPY docs/app_diagram.png ./docs/app_diagram.png

RUN useradd --create-home app && chown -R app /app/local
USER app

# The review snapshot date: the "last 30 days" views stay filled however long the demo runs.
ENV PUBLIC_DEMO=true AS_OF=2026-12-10T12:00:00

EXPOSE 8501
CMD ["streamlit", "run", "main.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true", "--browser.gatherUsageStats=false"]
