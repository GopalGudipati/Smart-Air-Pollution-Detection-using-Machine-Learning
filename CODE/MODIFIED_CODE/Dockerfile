FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Production WSGI server (installed only in the image; Windows-local dev uses Flask directly).
# Single worker with 8 threads: the OpenAQ rate-pacing and caches in forecasting/openaq.py
# are per-process, so extra workers would multiply the API request rate.
RUN pip install --no-cache-dir "gunicorn>=23,<28"

COPY . .

ENV FLASK_HOST=0.0.0.0 FLASK_DEBUG=0
EXPOSE 5000
# ${PORT:-5000}: Render assigns PORT dynamically; Fly/local Docker use 5000.
CMD ["sh", "-c", "gunicorn --bind 0.0.0.0:${PORT:-5000} --workers 1 --threads 8 --timeout 300 app:webapp"]
