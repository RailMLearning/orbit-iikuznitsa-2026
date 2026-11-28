FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libespeak-ng1 \
    && rm -rf /var/lib/apt/lists/*
COPY app.py domain.py voice.py transcript.py audio_notes.py ./
COPY web/ ./web/
RUN useradd -r -m orbit && mkdir data && chown orbit:orbit data
USER orbit
VOLUME ["/app/data"]
EXPOSE 8765
CMD ["python", "app.py", "--bind", "0.0.0.0", "--port", "8765"]
