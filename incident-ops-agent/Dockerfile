FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 INCIDENT_OPS_DB=/app/state/runs.db
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 appuser && mkdir -p /app/state && chown appuser:appuser /app/state
COPY incident_ops ./incident_ops
USER appuser
EXPOSE 8000
CMD ["uvicorn", "incident_ops.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
