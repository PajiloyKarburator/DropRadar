FROM python:3.12-slim
WORKDIR /app
# libgomp нужен LightGBM
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY config.yaml .
COPY src ./src
COPY data/demo ./data/demo
COPY models ./models
COPY reports ./reports
COPY frontend/dist ./frontend/dist
ENV PYTHONPATH=/app/src PYTHONIOENCODING=utf-8
EXPOSE 8000
CMD ["python", "-m", "dropradar", "serve", "--host", "0.0.0.0", "--port", "8000"]
