# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
Signing router — sign records locally (via dirctl) and verify via gRPC.

The agntcy-dir SDK's SignRequest / VerifyRequest use `record_ref` (a RecordRef
protobuf), not a bare `cid` string.
"""

from __future__ import annotations

import grpc
from agntcy.dir_sdk.models import core_v1, sign_v1
from fastapi import APIRouter, HTTPException, status

from app.dependencies import DirClient
from app.schemas import SignRequest, SignResponse, VerifyRequest, VerifyResponse

router = APIRouter(prefix="/signing", tags=["Signing"])


def _handle_grpc(exc: grpc.RpcError) -> HTTPException:
    code_map = {
        grpc.StatusCode.NOT_FOUND: status.HTTP_404_NOT_FOUND,
        grpc.StatusCode.UNAVAILABLE: status.HTTP_503_SERVICE_UNAVAILABLE,
        grpc.StatusCode.PERMISSION_DENIED: status.HTTP_403_FORBIDDEN,
        grpc.StatusCode.INVALID_ARGUMENT: status.HTTP_422_UNPROCESSABLE_ENTITY,
    }
    return HTTPException(
        status_code=code_map.get(exc.code(), 500),
        detail=exc.details(),
    )


@router.post(
    "/sign",
    response_model=SignResponse,
    summary="Sign a record (cosign key or OIDC token)",
    description=(
        "Signs the record identified by *cid*. Supports cosign-compatible private "
        "keys (PEM/file path) or keyless OIDC identity tokens (Sigstore Fulcio/Rekor)."
    ),
)
async def sign_record(body: SignRequest, client: DirClient) -> SignResponse:
    try:
        ref = core_v1.RecordRef(cid=body.cid)
        provider = None
        provider_type = "key"

        if body.id_token:
            provider = sign_v1.SignRequestProvider(
                oidc=sign_v1.SignWithOIDC(id_token=body.id_token)
            )
            provider_type = "oidc"
        elif body.private_key:
            pwd = body.password.encode("utf-8") if body.password else b""
            provider = sign_v1.SignRequestProvider(
                key=sign_v1.SignWithKey(private_key=body.private_key, password=pwd)
            )
            provider_type = "key"

        sign_req = sign_v1.SignRequest(record_ref=ref, provider=provider)
        client.sign(sign_req)
        return SignResponse(success=True, provider_type=provider_type)
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc


@router.post(
    "/verify",
    response_model=VerifyResponse,
    summary="Verify a record signature",
    description=(
        "Verifies the signature of the record identified by *cid*. "
        "Supports local verification or server-cached verification via from_server=True."
    ),
)
async def verify_record(body: VerifyRequest, client: DirClient) -> VerifyResponse:
    try:
        ref = core_v1.RecordRef(cid=body.cid)
        verify_req = sign_v1.VerifyRequest(record_ref=ref, from_server=body.from_server)
        resp = client.verify(verify_req)

        success = getattr(resp, "success", getattr(resp, "valid", True))
        signers = []
        if hasattr(resp, "signers"):
            for s in resp.signers:
                which = s.WhichOneof("type") if hasattr(s, "WhichOneof") else getattr(s, "type", "key")
                signers.append(which or "key")
        if not signers:
            signers = ["key"]

        err_msg = getattr(resp, "error_message", None) or None
        return VerifyResponse(
            valid=bool(success),
            success=bool(success),
            signers=signers,
            error_message=err_msg,
        )
    except grpc.RpcError as exc:
        raise _handle_grpc(exc) from exc
