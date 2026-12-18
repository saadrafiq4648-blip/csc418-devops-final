FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY orders_app.py .

EXPOSE 5002

CMD ["gunicorn", "--workers", "1", "--threads", "8", "--bind", "0.0.0.0:5002", "orders_app:app"]
