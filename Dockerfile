FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
COPY app ./app
COPY static ./static
COPY agent_tool.py .

ENV DATA_DIR=/data \
    PORT=8000 \
    PYTHONUNBUFFERED=1 \
    MALLOC_ARENA_MAX=2 \
    MALLOC_MMAP_THRESHOLD_=262144 \
    MALLOC_TRIM_THRESHOLD_=262144
VOLUME ["/data"]
# 8000: sayt va API, 9092: Asterisk AudioSocket (faqat TELEPHONY=asterisk bo'lsa)
EXPOSE 8000 9092

# Ishonchli proksi orqasida (Railway, Render, nginx) FORWARDED_ALLOW_IPS ni o'rnating, aks holda uvicorn
# faqat 127.0.0.1 dan kelgan X-Forwarded-For sarlavhasiga ishonadi.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --timeout-graceful-shutdown 5 --ws-max-size 262144 --ws-per-message-deflate false"]
