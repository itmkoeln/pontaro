FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UNIFI_BRIDGE_CONFIG=/app/config.yaml

WORKDIR /app

COPY pyproject.toml README.md ./
COPY unifi_bridge ./unifi_bridge

RUN pip install --no-cache-dir . \
    && useradd --create-home --uid 10001 bridge \
    && mkdir -p /data \
    && chown -R bridge:bridge /app /data

USER bridge

EXPOSE 8090

VOLUME ["/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8090/health', timeout=3)"

ENTRYPOINT ["unifi-bridge"]
