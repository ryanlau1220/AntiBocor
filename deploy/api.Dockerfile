FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/app/apps/api/.venv
RUN pip install --no-cache-dir uv
WORKDIR /app/apps/api
COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY apps/api/alembic.ini ./
COPY apps/api/antibocor ./antibocor
ENV PATH="/app/apps/api/.venv/bin:$PATH"
CMD ["sh", "-c", "python -m antibocor.deploy && exec uvicorn antibocor.api.main:app --host 127.0.0.1 --port 18080 --proxy-headers --forwarded-allow-ips=127.0.0.1"]
