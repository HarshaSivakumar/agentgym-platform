# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
Pydantic schemas for every API request / response body.
Protobuf objects are serialised/deserialised via google.protobuf.json_format.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


# =========================================================================== #
# Shared
# =========================================================================== #

class CIDRef(BaseModel):
    cid: str = Field(..., description="Content-addressable identifier (CID).")


# =========================================================================== #
# Store
# =========================================================================== #

class PushRequest(BaseModel):
    records: list[dict[str, Any]] = Field(
        ...,
        description=(
            "List of OASF-compliant agent-record dictionaries. "
            "Each dict is converted to a core_v1.Record(data=...) protobuf."
        ),
        examples=[
            [
                {
                    "name": "my-agent",
                    "version": "v1.0.0",
                    "schema_version": "1.1.0",
                    "description": "Example agent",
                    "authors": ["AGNTCY"],
                }
            ]
        ],
    )


class PushResponse(BaseModel):
    cids: list[str] = Field(..., description="CIDs of the pushed records.")


class PullRequest(BaseModel):
    cids: list[str] = Field(..., description="CIDs to pull from the store.")


class PullResponse(BaseModel):
    records: list[dict[str, Any]] = Field(
        ..., description="Pulled records as JSON-serialised protobuf objects."
    )


class LookupRequest(BaseModel):
    cids: list[str] = Field(
        ..., description="CIDs to look up (metadata only, no content download)."
    )


class LookupResponse(BaseModel):
    metadatas: list[dict[str, Any]]


class DeleteRequest(BaseModel):
    cids: list[str] = Field(..., description="CIDs to delete from the store.")


# =========================================================================== #
# Routing
# =========================================================================== #

class PublishRequest(BaseModel):
    cids: list[str] = Field(..., description="CIDs to publish to the routing layer.")


class UnpublishRequest(BaseModel):
    cids: list[str] = Field(..., description="CIDs to remove from the routing layer.")


class RoutingQuery(BaseModel):
    type: str = Field(
        ...,
        description=(
            "Query type constant name: RECORD_QUERY_TYPE_SKILL | "
            "RECORD_QUERY_TYPE_LOCATOR | RECORD_QUERY_TYPE_MODULE | …"
        ),
        examples=["RECORD_QUERY_TYPE_SKILL"],
    )
    value: str = Field(..., description="Query value / filter string.")


class ListRoutingRequest(BaseModel):
    queries: list[RoutingQuery] = Field(default_factory=list)


class ListRoutingResponse(BaseModel):
    entries: list[dict[str, Any]]


class SearchRoutingRequest(BaseModel):
    queries: list[RoutingQuery] = Field(
        default_factory=list,
        description="Typed queries for semantic routing search (SKILL, LOCATOR, MODULE, DOMAIN).",
    )
    limit: int = Field(default=10, ge=1, le=1000)
    min_match_score: float = Field(default=0.0, ge=0.0, le=1.0)

class SearchRoutingResponse(BaseModel):
    results: list[dict[str, Any]]


# =========================================================================== #
# Search
# =========================================================================== #

class SearchQuery(BaseModel):
    type: str = Field(
        ...,
        description=(
            "Query type constant name: RECORD_QUERY_TYPE_VERSION | "
            "RECORD_QUERY_TYPE_ANNOTATION | RECORD_QUERY_TYPE_SKILL | …"
        ),
        examples=["RECORD_QUERY_TYPE_VERSION"],
    )
    value: str = Field(..., description="Query value / filter string.")


class SearchRecordsRequest(BaseModel):
    queries: list[SearchQuery] = Field(default_factory=list)
    query: str | None = Field(
        default=None, description="Optional free-text fallback query."
    )
    limit: int = Field(default=10, ge=1, le=1000)


class SearchRecordsResponse(BaseModel):
    records: list[dict[str, Any]]


class SearchCIDsRequest(BaseModel):
    queries: list[SearchQuery] = Field(default_factory=list)
    query: str | None = Field(default=None, description="Optional free-text fallback.")
    limit: int = Field(default=10, ge=1, le=1000)


class SearchCIDsResponse(BaseModel):
    cids: list[str]


# =========================================================================== #
# Naming
# =========================================================================== #

class ResolveRequest(BaseModel):
    name: str = Field(..., description="Agent name to resolve.")
    version: str | None = Field(default=None, description="Optional version string.")


class ResolveResponse(BaseModel):
    cid: str


class VerificationInfoRequest(BaseModel):
    name: str
    version: str | None = None


class VerificationInfoResponse(BaseModel):
    info: dict[str, Any]


# =========================================================================== #
# Signing
# =========================================================================== #

# =========================================================================== #
# Signing & Verification
# =========================================================================== #

class SignRequest(BaseModel):
    cid: str = Field(..., description="CID of the record to sign.")
    private_key: str | None = Field(None, description="Path to cosign private key file or PEM content.")
    password: str | None = Field(None, description="Optional password for private key decryption.")
    id_token: str | None = Field(None, description="OIDC identity token for keyless Sigstore Fulcio/Rekor signing.")


class SignResponse(BaseModel):
    success: bool = True
    provider_type: str = "key"


class VerifyRequest(BaseModel):
    cid: str = Field(..., description="CID of the record to verify.")
    from_server: bool = Field(False, description="Fetch the server's cached verification result.")


class VerifyResponse(BaseModel):
    valid: bool = True
    success: bool = True
    signers: list[str] = Field(default_factory=list, description="Signer types (e.g. ['key', 'oidc']).")
    error_message: str | None = None


# =========================================================================== #
# Health
# =========================================================================== #

class HealthResponse(BaseModel):
    status: str
    server_address: str
    auth_mode: str
    postgres: str | None = "not_configured"
    redis: str | None = "not_configured"
    foundry: str | None = "not_configured"
    observability: str | None = "active"


# =========================================================================== #
# Referrers
# =========================================================================== #

class PushReferrerItem(BaseModel):
    cid: str = Field(..., description="Target record CID.")
    type: str = Field(..., description="Referrer type (e.g. signature, attestation, SBOM).")
    data: dict[str, Any] = Field(default_factory=dict, description="Arbitrary referrer metadata/data dictionary.")
    annotations: dict[str, str] = Field(default_factory=dict)


class PushReferrersRequest(BaseModel):
    referrers: list[PushReferrerItem]


class PushReferrersResponse(BaseModel):
    results: list[dict[str, Any]]


class PullReferrerItem(BaseModel):
    cid: str
    referrer_type: str = ""


class PullReferrersRequest(BaseModel):
    referrers: list[PullReferrerItem]


class PullReferrersResponse(BaseModel):
    results: list[dict[str, Any]]


class DeleteReferrerRequest(BaseModel):
    cid: str
    referrer_type: str = ""


class DeleteReferrerResponse(BaseModel):
    results: dict[str, Any]


# =========================================================================== #
# Publications
# =========================================================================== #

class CreatePublicationRequest(BaseModel):
    cids: list[str]


class CreatePublicationResponse(BaseModel):
    publication_id: str


class GetPublicationResponse(BaseModel):
    publication: dict[str, Any]


class ListPublicationsRequest(BaseModel):
    limit: int = 20
    offset: int = 0


class ListPublicationsResponse(BaseModel):
    publications: list[dict[str, Any]]


# =========================================================================== #
# Federation Sync
# =========================================================================== #

class CreateFederationSyncRequest(BaseModel):
    remote_directory_url: str
    cids: list[str] = Field(default_factory=list)
    remote_registry_url: str = ""
    repository_name: str = ""


class CreateFederationSyncResponse(BaseModel):
    sync_id: str


class GetFederationSyncResponse(BaseModel):
    sync: dict[str, Any]


class ListFederationSyncsRequest(BaseModel):
    limit: int = 20
    offset: int = 0


class ListFederationSyncsResponse(BaseModel):
    syncs: list[dict[str, Any]]
