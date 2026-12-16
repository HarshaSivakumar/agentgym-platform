# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
Federation sync router — manages synchronization with remote directories and registries.
"""

from __future__ import annotations

import grpc
from agntcy.dir_sdk.models import store_v1
from fastapi import APIRouter, HTTPException, status
from google.protobuf.json_format import MessageToDict

from app.dependencies import DirClient
from app.schemas import (
    CreateFederationSyncRequest,
    CreateFederationSyncResponse,
    GetFederationSyncResponse,
    ListFederationSyncsRequest,
    ListFederationSyncsResponse,
)

router = APIRouter(prefix="/federation", tags=["Federation"])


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


@router.post(
    "/sync/create",
    response_model=CreateFederationSyncResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a federation sync job",
    description="Synchronizes records between this Directory and a remote Directory or OCI registry.",
)
async def create_federation_sync(
    body: CreateFederationSyncRequest, client: DirClient
) -> CreateFederationSyncResponse:
    try:
        req = store_v1.CreateSyncRequest(
            remote_directory_url=body.remote_directory_url,
            cids=body.cids,
            remote_registry_url=body.remote_registry_url,
            repository_name=body.repository_name,
        )
        resp = client.create_sync(req)
        sync_id = getattr(resp, "sync_id", str(resp))
        return CreateFederationSyncResponse(sync_id=sync_id)
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


@router.get(
    "/sync/{sync_id}",
    response_model=GetFederationSyncResponse,
    summary="Get federation sync status",
    description="Retrieves the current status and details of a federation sync job.",
)
async def get_federation_sync(sync_id: str, client: DirClient) -> GetFederationSyncResponse:
    try:
        req = store_v1.GetSyncRequest(sync_id=sync_id)
        resp = client.get_sync(req)
        return GetFederationSyncResponse(sync=MessageToDict(resp))
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


@router.post(
    "/sync/list",
    response_model=ListFederationSyncsResponse,
    summary="List federation sync jobs",
    description="Lists all federation sync jobs with pagination.",
)
async def list_federation_syncs(
    body: ListFederationSyncsRequest, client: DirClient
) -> ListFederationSyncsResponse:
    try:
        req = store_v1.ListSyncsRequest(limit=body.limit, offset=body.offset)
        items = client.list_syncs(req)
        return ListFederationSyncsResponse(syncs=[MessageToDict(i) for i in items])
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


@router.delete(
    "/sync/{sync_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a federation sync job",
    description="Deletes or cancels a federation sync job.",
)
async def delete_federation_sync(sync_id: str, client: DirClient) -> None:
    try:
        req = store_v1.DeleteSyncRequest(sync_id=sync_id)
        client.delete_sync(req)
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc

