FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 STUDIO_DATA=/data
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && ffmpeg -hide_banner -filters 2>/dev/null | grep -q flite \
    && useradd --create-home --uid 10001 studio && mkdir /data && chown studio /data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY studio/ studio/
USER studio
EXPOSE 8080
CMD ["python","-m","uvicorn","studio.app:app","--host","0.0.0.0","--port","8080"]
