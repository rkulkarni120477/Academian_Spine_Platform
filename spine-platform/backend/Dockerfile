FROM python:3.11-slim-bookworm AS build
WORKDIR /build
COPY requirements.lock pyproject.toml ./
COPY src ./src
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r requirements.lock \
    && pip wheel --no-cache-dir --no-deps --wheel-dir /wheels .

FROM python:3.11-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY alembic.ini ./
COPY alembic ./alembic
RUN groupadd --gid 10001 spine && useradd --uid 10001 --gid spine --no-create-home spine
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir --no-index --find-links=/wheels academian-spine-platform \
    && rm -rf /wheels
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]
CMD ["python", "-m", "uvicorn", "spine_platform.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
