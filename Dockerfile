FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home pilot && mkdir -p /app/pilot-data && chown pilot:pilot /app/pilot-data
COPY src ./src
ENV PYTHONPATH=/app/src CARTPULSE_DB=/app/pilot-data/pilot.sqlite3
USER pilot
EXPOSE 8000
CMD ["uvicorn","cartpulse.api:app","--host","0.0.0.0","--port","8000"]
