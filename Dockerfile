FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/var/cache/opendub/huggingface \
    OPENDUB_UPLOAD_DIR=/tmp/opendub/uploads

RUN groupadd --system opendub \
    && useradd --system --gid opendub --home-dir /home/opendub opendub \
    && mkdir -p /var/cache/opendub /tmp/opendub/uploads /var/lib/opendub /home/opendub \
    && chown -R opendub:opendub /var/cache/opendub /tmp/opendub /var/lib/opendub /home/opendub

WORKDIR /app

COPY apps/server/requirements.txt ./requirements.txt
RUN apt-get update \
    && apt-get install --no-install-recommends -y git build-essential libgomp1 \
    && apt-mark manual libgomp1 \
    && pip install --no-cache-dir -r requirements.txt \
    && apt-get purge -y --auto-remove git build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY --chown=opendub:opendub apps/server/opendub_server ./opendub_server

USER opendub

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
    CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health', timeout=4)"

CMD ["uvicorn", "opendub_server.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
