FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DOWNLOADS_DIR=/app/data/sandbox \
    AGROLOG_LEDGER_PATH=/app/data/audit_ledger.jsonl \
    AGROLOG_DB_PATH=/app/data/agrolog_state.db

WORKDIR /app

COPY gateway/requirements.txt ./gateway/requirements.txt
RUN pip install --upgrade pip && \
    pip install "mcp>=1.9,<2" "openpyxl>=3.1,<4" "pypdf>=5,<7" "defusedxml>=0.7.1,<1" -r gateway/requirements.txt

COPY agrolog-mcp ./agrolog-mcp
COPY agrolob-mcp ./agrolob-mcp
COPY arquivos-baixados-mcp ./arquivos-baixados-mcp
COPY agrolog-copilot ./agrolog-copilot
COPY agrochain-mcp ./agrochain-mcp
COPY agrologistics-mcp ./agrologistics-mcp
COPY agents ./agents
COPY gateway ./gateway
COPY migrations ./migrations

RUN pip install --no-deps -e ./agrolog-mcp -e ./agrolob-mcp -e ./arquivos-baixados-mcp -e ./agrolog-copilot && \
    useradd --create-home --shell /usr/sbin/nologin appuser && \
    mkdir -p /app/data/sandbox && \
    chown -R appuser:appuser /app/data

USER appuser
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)" || exit 1

CMD ["uvicorn", "gateway.main:app", "--host", "0.0.0.0", "--port", "8000"]
