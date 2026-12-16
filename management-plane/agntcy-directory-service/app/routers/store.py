# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
Store router — push, pull, lookup, delete records in the Directory store.
"""

from __future__ import annotations

import grpc
from agntcy.dir_sdk.models import core_v1, store_v1
from fastapi import APIRouter, HTTPException, status
from google.protobuf.json_format import MessageToDict

from app.dependencies import DirClient
from app.schemas import (
    DeleteReferrerRequest,
    DeleteReferrerResponse,
    DeleteRequest,
    LookupRequest,
    LookupResponse,
    PullReferrersRequest,
    PullReferrersResponse,
    PullRequest,
    PullResponse,
    PushReferrersRequest,
    PushReferrersResponse,
    PushRequest,
    PushResponse,
)

router = APIRouter(prefix="/store", tags=["Store"])


def _cids_to_refs(cids: list[str]) -> list[core_v1.RecordRef]:
    return [core_v1.RecordRef(cid=cid) for cid in cids]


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


# --------------------------------------------------------------------------- #
# Push
# --------------------------------------------------------------------------- #

@router.post(
    "/push",
    response_model=PushResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Push records to the store",
    description=(
        "Accepts a list of OASF-compliant agent-record dictionaries, converts "
        "each to a `core_v1.Record` protobuf, pushes them to the Directory store, "
        "and returns the resulting CIDs."
    ),
)
async def push_records(body: PushRequest, client: DirClient) -> PushResponse:
    try:
        records = [core_v1.Record(data=rec) for rec in body.records]
        refs = client.push(records)
        return PushResponse(cids=[ref.cid for ref in refs])
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


# --------------------------------------------------------------------------- #
# Pull
# --------------------------------------------------------------------------- #

@router.post(
    "/pull",
    response_model=PullResponse,
    summary="Pull records from the store",
    description="Downloads full record content for each CID provided.",
)
async def pull_records(body: PullRequest, client: DirClient) -> PullResponse:
    try:
        refs = _cids_to_refs(body.cids)
        records = client.pull(refs)
        return PullResponse(records=[MessageToDict(r) for r in records])
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


# --------------------------------------------------------------------------- #
# Lookup
# --------------------------------------------------------------------------- #

@router.post(
    "/lookup",
    response_model=LookupResponse,
    summary="Lookup record metadata",
    description="Retrieves metadata for the given CIDs without downloading content.",
)
async def lookup_records(body: LookupRequest, client: DirClient) -> LookupResponse:
    try:
        refs = _cids_to_refs(body.cids)
        metas = client.lookup(refs)
        return LookupResponse(metadatas=[MessageToDict(m) for m in metas])
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


# --------------------------------------------------------------------------- #
# Delete
# --------------------------------------------------------------------------- #

@router.delete(
    "/delete",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete records from the store",
    description="Permanently removes the records identified by the given CIDs.",
)
async def delete_records(body: DeleteRequest, client: DirClient) -> None:
    try:
        refs = _cids_to_refs(body.cids)
        client.delete(refs)
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


# --------------------------------------------------------------------------- #
# Referrers
# --------------------------------------------------------------------------- #

@router.post(
    "/referrers/push",
    response_model=PushReferrersResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Push referrers to records in the store",
    description="Attaches referrers (signatures, attestations, SBOMs) to existing records.",
)
async def push_referrers(body: PushReferrersRequest, client: DirClient) -> PushReferrersResponse:
    try:
        reqs = [
            store_v1.PushReferrerRequest(
                record_ref=core_v1.RecordRef(cid=item.cid),
                type=item.type,
                annotations=item.annotations,
                data=item.data,
            )
            for item in body.referrers
        ]
        resps = client.push_referrer(reqs)
        return PushReferrersResponse(results=[MessageToDict(r) for r in resps])
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


@router.post(
    "/referrers/pull",
    response_model=PullReferrersResponse,
    summary="Pull referrers from the store",
    description="Fetches attached referrers for the specified records.",
)
async def pull_referrers(body: PullReferrersRequest, client: DirClient) -> PullReferrersResponse:
    try:
        reqs = [
            store_v1.PullReferrerRequest(
                record_ref=core_v1.RecordRef(cid=item.cid),
                referrer_type=item.referrer_type,
            )
            for item in body.referrers
        ]
        resps = client.pull_referrer(reqs)
        return PullReferrersResponse(results=[MessageToDict(r) for r in resps])
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


@router.delete(
    "/referrers/delete",
    response_model=DeleteReferrerResponse,
    summary="Delete referrer from the store",
    description="Deletes an attached referrer from a record.",
)
async def delete_referrer(body: DeleteReferrerRequest, client: DirClient) -> DeleteReferrerResponse:
    try:
        req = store_v1.DeleteReferrerRequest(
            record=core_v1.RecordRef(cid=body.cid),
            referrer_type=body.referrer_type,
        )
        resp = client.delete_referrer(req)
        return DeleteReferrerResponse(results=MessageToDict(resp) if resp else {})
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


