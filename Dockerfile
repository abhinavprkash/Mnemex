FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .

COPY alembic.ini ./
COPY migrations ./migrations
COPY scripts ./scripts

RUN useradd --create-home --uid 10001 hydradb && \
    mkdir -p /app/data && chown -R hydradb:hydradb /app
USER hydradb

EXPOSE 8000
CMD ["sh", "-c", "python -m alembic upgrade head && uvicorn hydradb.main:app --host 0.0.0.0 --port 8000"]
