FROM python:3.12-slim

WORKDIR /app
ENV PYTHONPATH=/app

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-eng \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt waitress==3.0.2

COPY . .

EXPOSE 10000

CMD ["sh", "-c", "test -n \"$DEMO_ADMIN_PASSWORD\" && test -n \"$DEMO_STUDENT_PASSWORD\" && python -m flask --app run db upgrade -d migrations/phase3c && python scripts/seed.py --deployment && exec waitress-serve --listen=\"0.0.0.0:${PORT:-10000}\" run:app"]

