FROM python:3.11-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
WORKDIR /reels
COPY requirements.txt /reels/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
ENTRYPOINT ["python", "/reels/herramientas/reel.py"]
