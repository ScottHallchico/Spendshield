FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY policies ./policies
COPY experiments/results ./experiments/results
COPY services ./services
COPY landing ./landing
COPY dashboard ./dashboard

EXPOSE 8080
CMD ["sh", "-c", "uvicorn services.control_plane_app:app --host 0.0.0.0 --port ${PORT:-8080}"]
