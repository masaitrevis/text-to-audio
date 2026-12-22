FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* && useradd -m -u 10002 narrator
RUN pip install --no-cache-dir kokoro-onnx==0.6.1
WORKDIR /voice
COPY server.py .
USER narrator
CMD ["python", "server.py"]
