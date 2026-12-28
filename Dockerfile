FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY media.py tracking.py workspace.py world.gz ./
COPY docker/app.py docker/atlas.py docker/mounts.py docker/server.py ./
COPY ui/photos.html ui/map.js ui/maps.js ui/route.js ./ui/
COPY docker/ui/common.js docker/ui/photos.js docker/ui/maps.html docker/ui/style.css ./ui/
USER 1000:1000
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz',timeout=3).read()"]
CMD ["python","server.py"]
