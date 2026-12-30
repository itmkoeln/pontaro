FROM python:3.12-slim

LABEL org.opencontainers.image.title="Pontaro" \
      org.opencontainers.image.description="Multi-Vendor UniFi Inform Proxy bridging OPNsense, pfSense, TP-Link Omada, MikroTik RouterOS, and AVM FRITZ!Box" \
      org.opencontainers.image.source="https://github.com/itmkoeln/pontaro" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UNIFI_BRIDGE_CONFIG=/app/config.yaml

WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY unifi_bridge ./unifi_bridge

RUN pip install --no-cache-dir . \
    && useradd --create-home --uid 10001 bridge \
    && mkdir -p /data \
    && chown -R bridge:bridge /app /data

USER bridge

EXPOSE 8090

VOLUME ["/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os,ssl,urllib.request; t=bool(os.getenv('API_TLS_CERTFILE') and os.getenv('API_TLS_KEYFILE')); p=os.getenv('API_PORT','8090'); u=('https' if t else 'http')+'://127.0.0.1:'+p+'/health'; urllib.request.urlopen(u,timeout=3,context=(ssl._create_unverified_context() if t else None))"

ENTRYPOINT ["pontaro"]
