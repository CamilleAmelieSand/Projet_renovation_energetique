FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Le simulateur appelle FastAPI et la page Visualisations interroge MotherDuck.
COPY app.py .
COPY pages/ ./pages/
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501"]
