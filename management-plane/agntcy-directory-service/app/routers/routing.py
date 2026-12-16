# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
Routing router — publish, unpublish, list, and search the routing layer.
"""

from __future__ import annotations

import asyncio
import grpc
from agntcy.dir_sdk.models import core_v1, routing_v1
from fastapi import APIRouter, HTTPException, Request, status
from google.protobuf.json_format import MessageToDict

from app.dependencies import DirClient
from app.foundry_sync import ensure_foundry_synced
from app.schemas import (
    CreatePublicationRequest,
    CreatePublicationResponse,
    GetPublicationResponse,
    ListPublicationsRequest,
    ListPublicationsResponse,
    ListRoutingRequest,
    ListRoutingResponse,
    PublishRequest,
    SearchRoutingRequest,
    SearchRoutingResponse,
    UnpublishRequest,
)

router = APIRouter(prefix="/routing", tags=["Routing"])

_QUERY_TYPE_MAP: dict[str, int] = {
    "RECORD_QUERY_TYPE_SKILL":   routing_v1.RECORD_QUERY_TYPE_SKILL,
    "RECORD_QUERY_TYPE_LOCATOR": routing_v1.RECORD_QUERY_TYPE_LOCATOR,
    "RECORD_QUERY_TYPE_MODULE":  routing_v1.RECORD_QUERY_TYPE_MODULE,
    "RECORD_QUERY_TYPE_DOMAIN":  routing_v1.RECORD_QUERY_TYPE_DOMAIN,
}


def _handle_grpc(exc: grpc.RpcError) -> HTTPException:
    code_map = {
        grpc.StatusCode.NOT_FOUND: status.HTTP_404_NOT_FOUND,
        grpc.StatusCode.ALREADY_EXISTS: status.HTTP_409_CONFLICT,
        grpc.StatusCode.INVALID_ARGUMENT: status.HTTP_422_UNPROCESSABLE_ENTITY,
        grpc.StatusCode.PERMISSION_DENIED: status.HTTP_403_FORBIDDEN,
        grpc.StatusCode.UNAVAILABLE: status.HTTP_503_SERVICE_UNAVAILABLE,
    }
    http_code = code_map.get(exc.code(), status.HTTP_500_INTERNAL_SERVER_ERROR)
    return HTTPException(status_code=http_code, detail=exc.details())


def _cids_to_record_refs(cids: list[str]) -> routing_v1.RecordRefs:
    refs = [core_v1.RecordRef(cid=cid) for cid in cids]
    return routing_v1.RecordRefs(refs=refs)


# --------------------------------------------------------------------------- #
# Publish
# --------------------------------------------------------------------------- #

@router.post(
    "/publish",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Publish CIDs to the routing layer",
    description="Makes the specified records discoverable via the routing layer.",
)
async def publish(body: PublishRequest, client: DirClient) -> None:
    try:
        record_refs = _cids_to_record_refs(body.cids)
        client.publish(routing_v1.PublishRequest(record_refs=record_refs))
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


# --------------------------------------------------------------------------- #
# Unpublish
# --------------------------------------------------------------------------- #

@router.post(
    "/unpublish",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Unpublish CIDs from the routing layer",
    description="Removes the specified records from the routing layer.",
)
async def unpublish(body: UnpublishRequest, client: DirClient) -> None:
    try:
        record_refs = _cids_to_record_refs(body.cids)
        client.unpublish(routing_v1.UnpublishRequest(record_refs=record_refs))
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


# --------------------------------------------------------------------------- #
# List
# --------------------------------------------------------------------------- #

@router.post(
    "/list",
    response_model=ListRoutingResponse,
    summary="List routing entries",
    description=(
        "Lists records in the routing layer, optionally filtered by one or more "
        "typed queries (skill, locator, module, domain, author)."
    ),
)
async def list_routing(
    body: ListRoutingRequest,
    request: Request,
    client: DirClient,
) -> ListRoutingResponse:
    await asyncio.to_thread(ensure_foundry_synced, request.app.state)
    try:
        queries = []
        for q in body.queries:
            q_type = _QUERY_TYPE_MAP.get(q.type)
            if q_type is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Unknown routing query type: {q.type!r}. "
                           f"Valid values: {list(_QUERY_TYPE_MAP)}",
                )
            queries.append(routing_v1.RecordQuery(type=q_type, value=q.value))

        list_request = routing_v1.ListRequest(queries=queries)
        entries = list(client.list(list_request))
        formatted = []
        for e in entries:
            if hasattr(e, "DESCRIPTOR"):
                formatted.append(MessageToDict(e))
            elif isinstance(e, dict):
                formatted.append(e)
            else:
                formatted.append({
                    "recordRef": {"cid": getattr(e, "cid", "")},
                    "labels": getattr(e, "labels", []),
                })
        return ListRoutingResponse(entries=formatted)
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


# --------------------------------------------------------------------------- #
# Search routing
# --------------------------------------------------------------------------- #

@router.post(
    "/search",
    response_model=SearchRoutingResponse,
    summary="Search the routing layer",
    description=(
        "Semantic search over the routing layer using typed RecordQuery objects. "
        "Each query specifies a type (SKILL, LOCATOR, MODULE, DOMAIN) and a value."
    ),
)
async def search_routing(
    body: SearchRoutingRequest,
    request: Request,
    client: DirClient,
) -> SearchRoutingResponse:
    await asyncio.to_thread(ensure_foundry_synced, request.app.state)
    try:
        # Build routing_v1.RecordQuery objects
        queries = []
        for q in body.queries:
            q_type = _QUERY_TYPE_MAP.get(q.type)
            if q_type is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Unknown routing query type: {q.type!r}. "
                           f"Valid values: {list(_QUERY_TYPE_MAP)}",
                )
            queries.append(routing_v1.RecordQuery(type=q_type, value=q.value))

        req = routing_v1.SearchRequest(queries=queries)
        results = client.search_routing(req)
        return SearchRoutingResponse(
            results=[MessageToDict(r) if hasattr(r, "DESCRIPTOR") else getattr(r, "__dict__", {}) for r in results]
        )
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


# --------------------------------------------------------------------------- #
# Publications
# --------------------------------------------------------------------------- #

@router.post(
    "/publications/create",
    response_model=CreatePublicationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a publication",
    description="Publishes a batch of CIDs and returns a publication ID.",
)
async def create_publication(body: CreatePublicationRequest, client: DirClient) -> CreatePublicationResponse:
    try:
        record_refs = _cids_to_record_refs(body.cids)
        resp = client.create_publication(routing_v1.PublishRequest(record_refs=record_refs))
        pub_id = getattr(resp, "publication_id", str(resp))
        return CreatePublicationResponse(publication_id=pub_id)
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


@router.get(
    "/publications/{publication_id}",
    response_model=GetPublicationResponse,
    summary="Get publication by ID",
    description="Retrieves publication details by its publication ID.",
)
async def get_publication(publication_id: str, client: DirClient) -> GetPublicationResponse:
    try:
        req = routing_v1.GetPublicationRequest(publication_id=publication_id)
        resp = client.get_publication(req)
        return GetPublicationResponse(publication=MessageToDict(resp))
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


@router.post(
    "/publications/list",
    response_model=ListPublicationsResponse,
    summary="List publications",
    description="Lists published publication records with pagination.",
)
async def list_publications(body: ListPublicationsRequest, client: DirClient) -> ListPublicationsResponse:
    try:
        req = routing_v1.ListPublicationsRequest(limit=body.limit, offset=body.offset)
        items = client.list_publication(req)
        return ListPublicationsResponse(publications=[MessageToDict(item) for item in items])
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc

