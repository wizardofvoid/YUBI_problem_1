FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7 AS runtime

ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY src/ ./src/
COPY data/ ./data/
COPY tests/ ./tests/
CMD ["python", "-m", "bondengine", "demo"]

FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7 AS test
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements-test.lock ./
RUN python -m pip install --no-cache-dir -r requirements-test.lock
COPY src/ ./src/
COPY data/ ./data/
COPY tests/ ./tests/
COPY benchmarks/ ./benchmarks/
CMD ["python", "-m", "unittest", "discover", "-s", "tests", "-v"]

FROM runtime
