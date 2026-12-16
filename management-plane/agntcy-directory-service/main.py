#!/usr/bin/env python
# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
Entry-point: run the Agntcy Directory Service with Uvicorn.

Usage:
    uv run main.py                       # defaults from .env / env vars
    uv run main.py --host 0.0.0.0 --port 8080
"""

from __future__ import annotations

import argparse
import logging

import uvicorn

from app.config import get_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)


def parse_args() -> argparse.Namespace:
    s = get_settings()
    p = argparse.ArgumentParser(description="Agntcy Directory FastAPI service")
    p.add_argument("--host", default=s.host)
    p.add_argument("--port", type=int, default=s.port)
    p.add_argument(
        "--log-level",
        default=s.log_level,
        choices=["debug", "info", "warning", "error", "critical"],
    )
    p.add_argument("--reload", action="store_true", default=s.debug)
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()
    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        log_level=args.log_level,
        reload=args.reload,
    )
