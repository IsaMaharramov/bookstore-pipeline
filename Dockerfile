FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pipeline ./pipeline
COPY sql ./sql
COPY data ./data

CMD ["sh", "-c", "python -m pipeline.run && python -m pipeline.report"]
