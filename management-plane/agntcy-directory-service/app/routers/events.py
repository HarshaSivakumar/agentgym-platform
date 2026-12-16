# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
Events router — server-sent events (SSE) stream from the Directory.

The agntcy-dir SDK's client.listen() is a blocking server-streaming gRPC call.
We wrap it in an async generator using asyncio.to_thread so it doesn't block
the uvicorn event loop.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator

import grpc
from agntcy.dir_sdk.models import events_v1
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from google.protobuf.json_format import MessageToDict

from app.dependencies import DirClient

router = APIRouter(prefix="/events", tags=["Events"])


async def _stream_events(
    client, request: Request
) -> AsyncGenerator[str, None]:
    """
    Yield SSE-formatted strings from the Directory event stream.
    Stops gracefully when the HTTP client disconnects.
    """
    listen_req = events_v1.ListenRequest()

    # Run blocking gRPC iteration on a thread pool
    queue: asyncio.Queue[dict | None] = asyncio.Queue()
    loop = asyncio.get_event_loop()

    def _producer() -> None:
        try:
            for event in client.listen(listen_req):
                loop.call_soon_threadsafe(queue.put_nowait, MessageToDict(event))
        except grpc.RpcError:
            pass
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, None)  # sentinel

    asyncio.get_event_loop().run_in_executor(None, _producer)

    while True:
        if await request.is_disconnected():
            break
        try:
            item = await asyncio.wait_for(queue.get(), timeout=1.0)
        except TimeoutError:
            yield ": keepalive\n\n"
            continue
        if item is None:
            break
        yield f"data: {json.dumps(item)}\n\n"


@router.get(
    "/listen",
    summary="Stream real-time Directory events (SSE)",
    description=(
        "Opens a persistent HTTP connection and streams events from the Directory "
        "as Server-Sent Events (SSE). Each event is a JSON-serialised protobuf "
        "event message prefixed with `data: `."
    ),
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def listen_events(request: Request, client: DirClient) -> StreamingResponse:
    return StreamingResponse(
        _stream_events(client, request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

