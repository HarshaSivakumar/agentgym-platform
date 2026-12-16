# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
Search router — full-text / semantic search over records and CIDs.
"""

from __future__ import annotations

import asyncio
import grpc
from agntcy.dir_sdk.models import search_v1
from fastapi import APIRouter, HTTPException, Request, status
from google.protobuf.json_format import MessageToDict

from app.dependencies import DirClient
from app.foundry_sync import ensure_foundry_synced
from app.schemas import (
    SearchCIDsRequest,
    SearchCIDsResponse,
    SearchRecordsRequest,
    SearchRecordsResponse,
)

router = APIRouter(prefix="/search", tags=["Search"])

_QUERY_TYPE_MAP: dict[str, int] = {
    "RECORD_QUERY_TYPE_UNSPECIFIED":     search_v1.RECORD_QUERY_TYPE_UNSPECIFIED,
    "RECORD_QUERY_TYPE_NAME":            search_v1.RECORD_QUERY_TYPE_NAME,
    "RECORD_QUERY_TYPE_VERSION":         search_v1.RECORD_QUERY_TYPE_VERSION,
    "RECORD_QUERY_TYPE_SKILL_ID":        search_v1.RECORD_QUERY_TYPE_SKILL_ID,
    "RECORD_QUERY_TYPE_SKILL_NAME":      search_v1.RECORD_QUERY_TYPE_SKILL_NAME,
    "RECORD_QUERY_TYPE_LOCATOR":         search_v1.RECORD_QUERY_TYPE_LOCATOR,
    "RECORD_QUERY_TYPE_MODULE_NAME":     search_v1.RECORD_QUERY_TYPE_MODULE_NAME,
    "RECORD_QUERY_TYPE_MODULE_ID":       search_v1.RECORD_QUERY_TYPE_MODULE_ID,
    "RECORD_QUERY_TYPE_DOMAIN_NAME":     search_v1.RECORD_QUERY_TYPE_DOMAIN_NAME,
    "RECORD_QUERY_TYPE_DOMAIN_ID":       search_v1.RECORD_QUERY_TYPE_DOMAIN_ID,
    "RECORD_QUERY_TYPE_CREATED_AT":      search_v1.RECORD_QUERY_TYPE_CREATED_AT,
    "RECORD_QUERY_TYPE_AUTHOR":          search_v1.RECORD_QUERY_TYPE_AUTHOR,
    "RECORD_QUERY_TYPE_SCHEMA_VERSION":  search_v1.RECORD_QUERY_TYPE_SCHEMA_VERSION,
    "RECORD_QUERY_TYPE_VERIFIED":        search_v1.RECORD_QUERY_TYPE_VERIFIED,
}


def _handle_grpc(exc: grpc.RpcError) -> HTTPException:
    code_map = {
        grpc.StatusCode.NOT_FOUND: status.HTTP_404_NOT_FOUND,
        grpc.StatusCode.UNAVAILABLE: status.HTTP_503_SERVICE_UNAVAILABLE,
        grpc.StatusCode.INVALID_ARGUMENT: status.HTTP_422_UNPROCESSABLE_ENTITY,
        grpc.StatusCode.PERMISSION_DENIED: status.HTTP_403_FORBIDDEN,
    }
    return HTTPException(
        status_code=code_map.get(exc.code(), 500),
        detail=exc.details(),
    )


def _build_queries(raw: list, free_text: str | None = None) -> list[search_v1.RecordQuery]:
    queries = []
    for q in raw:
        q_type = _QUERY_TYPE_MAP.get(q.type)
        if q_type is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown search query type: {q.type!r}. "
                       f"Valid values: {list(_QUERY_TYPE_MAP)}",
            )
        queries.append(search_v1.RecordQuery(type=q_type, value=q.value))
    if free_text:
        queries.append(search_v1.RecordQuery(type=search_v1.RECORD_QUERY_TYPE_NAME, value=free_text))
    return queries


# --------------------------------------------------------------------------- #
# Search records (full content)
# --------------------------------------------------------------------------- #

@router.post(
    "/records",
    response_model=SearchRecordsResponse,
    summary="Full-text / semantic search — returns full records",
    description=(
        "Searches the Directory for matching agent records. Supply either structured "
        "`queries` (typed) or a plain-text `query` string."
    ),
)
async def search_records(
    body: SearchRecordsRequest,
    request: Request,
    client: DirClient,
) -> SearchRecordsResponse:
    await asyncio.to_thread(ensure_foundry_synced, request.app.state)
    try:
        queries = _build_queries(body.queries, body.query)
        req = search_v1.SearchRecordsRequest(
            queries=queries,
            limit=body.limit,
        )
        results = client.search_records(req)
        return SearchRecordsResponse(records=[MessageToDict(r) for r in results])
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


# --------------------------------------------------------------------------- #
# Search CIDs only
# --------------------------------------------------------------------------- #

@router.post(
    "/cids",
    response_model=SearchCIDsResponse,
    summary="Search — returns CIDs only",
    description=(
        "Lightweight CID-only search. Useful when you only need identifiers and "
        "want to fetch full records selectively via /store/pull."
    ),
)
async def search_cids(
    body: SearchCIDsRequest,
    request: Request,
    client: DirClient,
) -> SearchCIDsResponse:
    await asyncio.to_thread(ensure_foundry_synced, request.app.state)
    try:
        queries = _build_queries(body.queries, body.query)
        req = search_v1.SearchCIDsRequest(
            queries=queries,
            limit=body.limit,
        )
        result = client.search_cids(req)
        # result may be a repeated field or a response object
        cids = list(result.cids) if hasattr(result, "cids") else list(result)
        return SearchCIDsResponse(cids=cids)
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc
