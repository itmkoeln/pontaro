"""CLI entrypoint for UniFi Bridge daemon."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
import sys

from unifi_bridge.api import ApiServer
from unifi_bridge.config import load_config
from unifi_bridge.daemon import BridgeDaemon
from unifi_bridge.db import Database


async def _run(config_path: str) -> None:
    config = load_config(config_path, allow_bootstrap=True)
    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    database: Database | None = None
    db_url = os.environ.get("DATABASE_URL") or config.database_url
    if db_url:
        database = Database(db_url)
        await database.init_schema()
        saved_cfg = await database.load_config()
        if saved_cfg is not None:
            saved_cfg.database_url = db_url
            config = saved_cfg
        else:
            config.database_url = db_url
            await database.save_config(config)

    daemon = BridgeDaemon(config, database=database)
    api_server = ApiServer(config.api, daemon)

    stop_event = asyncio.Event()

    def _signal_handler() -> None:
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _signal_handler)
        except NotImplementedError:
            # Windows event loop fallback
            signal.signal(sig, lambda *_: stop_event.set())

    await api_server.start()
    await daemon.start()
    try:
        await stop_event.wait()
    finally:
        await daemon.stop()
        await api_server.stop()
        if database is not None:
            await database.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="UniFi Inform Proxy Bridge Daemon")
    parser.add_argument(
        "-c",
        "--config",
        default=os.environ.get("UNIFI_BRIDGE_CONFIG", "/app/config.yaml"),
        help="Path to YAML configuration file (default: $UNIFI_BRIDGE_CONFIG or /app/config.yaml)",
    )
    args = parser.parse_args()
    try:
        asyncio.run(_run(args.config))
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
