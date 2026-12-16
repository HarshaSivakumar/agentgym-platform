# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
Naming router — resolve names to CIDs and retrieve verification info.
"""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
import grpc
from fastapi import APIRouter, HTTPException, status
from google.protobuf.json_format import MessageToDict

from app.dependencies import DirClient
from app.schemas import (
    ResolveRequest,
    ResolveResponse,
    VerificationInfoRequest,
    VerificationInfoResponse,
)

router = APIRouter(prefix="/naming", tags=["Naming"])


def _clean_obj(val: Any) -> Any:
    if isinstance(val, dict):
        return {k: _clean_obj(v) for k, v in val.items()}
    if isinstance(val, list):
        return [_clean_obj(v) for v in val]
    if hasattr(val, "isoformat"):
        return val.isoformat()
    return val


def _handle_grpc(exc: grpc.RpcError) -> HTTPException:
    code_map = {
        grpc.StatusCode.NOT_FOUND: status.HTTP_404_NOT_FOUND,
        grpc.StatusCode.UNAVAILABLE: status.HTTP_503_SERVICE_UNAVAILABLE,
        grpc.StatusCode.PERMISSION_DENIED: status.HTTP_403_FORBIDDEN,
    }
    return HTTPException(
        status_code=code_map.get(exc.code(), 500),
        detail=exc.details(),
    )


@router.post(
    "/resolve",
    response_model=ResolveResponse,
    summary="Resolve a name to a CID",
    description=(
        "Resolves a human-readable agent name (and optional version) to its "
        "content-addressable CID in the Directory."
    ),
)
async def resolve(body: ResolveRequest, client: DirClient) -> ResolveResponse:
    try:
        kwargs: dict = {"name": body.name}
        if body.version:
            kwargs["version"] = body.version
        resp = client.resolve(**kwargs)
        cid = ""
        if hasattr(resp, "records") and resp.records:
            cid = resp.records[0].cid
        elif hasattr(resp, "ref") and resp.ref:
            cid = resp.ref.cid
        return ResolveResponse(cid=cid)
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc


@router.post(
    "/verification-info",
    response_model=VerificationInfoResponse,
    summary="Get signing / verification metadata",
    description=(
        "Returns the signing and verification metadata associated with a named "
        "agent record."
    ),
)
async def get_verification_info(
    body: VerificationInfoRequest, client: DirClient
) -> VerificationInfoResponse:
    try:
        kwargs: dict = {"name": body.name}
        if body.version:
            kwargs["version"] = body.version
        info = client.get_verification_info(**kwargs)
        if is_dataclass(info):
            info_dict = asdict(info)
        elif hasattr(info, "DESCRIPTOR"):
            info_dict = MessageToDict(info)
        elif isinstance(info, dict):
            info_dict = info
        else:
            info_dict = getattr(info, "__dict__", {})
        return VerificationInfoResponse(info=_clean_obj(info_dict))
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc

