FROM python:3.12-slim
WORKDIR /app
# XGBoost utilise la bibliothèque OpenMP pour ses calculs.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY api.py .
# Compose monte le modèle entraîné à côté de api.py.
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
