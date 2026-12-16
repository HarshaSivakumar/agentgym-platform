# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
FastAPI dependency — provides the shared agntcy-dir Client instance
that is set during application lifespan startup.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status


def get_dir_client(request: Request) -> Any:
    """
    FastAPI dependency that returns the directory client stored in app.state.
    Raises 503 if the client has not been initialised (startup failed).
    """
    client: Client | None = getattr(request.app.state, "dir_client", None)
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Directory client is not initialised. Check server configuration.",
        )
    return client


DirClient = Annotated[Any, Depends(get_dir_client)]

