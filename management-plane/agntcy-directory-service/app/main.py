# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
FastAPI application — Agntcy Directory Service.

Lifespan:
  startup:
    - build agntcy-dir Client, store in app.state.dir_client
    - configure Azure AI Foundry credential + project endpoint
    - optionally start auto-sync scheduler if FOUNDRY_AUTO_SYNC_ENABLED=true
  shutdown:
    - stop auto-sync scheduler
    - close gRPC channel (if supported)

Routers:
  /store    — push, pull, lookup, delete
  /routing  — publish, unpublish, list, search
  /search   — records and CIDs search
  /naming   — resolve, verification-info
  /signing  — sign (local dirctl), verify (gRPC)
  /events   — SSE stream
  /foundry  — manual and auto-sync from Microsoft Azure AI Foundry
"""

from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from app.client_factory import build_client
from app.config import get_settings
from app.observability import init_observability
from app.routers import agentgym, events, federation, foundry, naming, observability, routing, search, signing, store
from app.schemas import HealthResponse
from app.scheduler import start_auto_sync, stop_auto_sync
from app.storage import get_deep_health_checks, get_storage_status, init_storage

logger = logging.getLogger(__name__)


# =========================================================================== #
# Azure Credential Helper
# =========================================================================== #

def _build_azure_credential(settings):
    """Instantiate the appropriate Azure credential based on settings."""
    # If access token is provided (e.g. Reader token), always prioritize static token credential
    if settings.foundry_access_token:
        from azure.core.credentials import AccessToken
        token = settings.foundry_access_token.strip()

        class _StaticTokenCredential:
            def get_token(self, *scopes, **kwargs):
                return AccessToken(token, expires_on=2147483647)

        return _StaticTokenCredential()

    mode = (settings.foundry_auth_mode or "default").lower()

    if mode == "client_secret":
        from azure.identity import ClientSecretCredential
        if not (settings.foundry_tenant_id and settings.foundry_client_id and settings.foundry_client_secret):
            logger.warning("foundry_auth_mode=client_secret but tenant/client_id/secret not all set.")
            return None
        return ClientSecretCredential(
            tenant_id=settings.foundry_tenant_id,
            client_id=settings.foundry_client_id,
            client_secret=settings.foundry_client_secret,
        )

    else:
        # Default: DefaultAzureCredential (covers env vars, managed identity, Azure CLI, etc.)
        from azure.identity import DefaultAzureCredential
        return DefaultAzureCredential()


# =========================================================================== #
# Lifespan
# =========================================================================== #

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    # 0. Initialize persistent storage (PostgreSQL & Redis with in-memory fallback)
    init_storage()

    # 0.1 Initialize Observability & Evaluation Engine (OpenTelemetry + AGNTCY Observe)
    init_observability()

    # 1. Directory gRPC client
    if getattr(app.state, "dir_client", None) is None:
        logger.info(
            "Connecting to Directory server at %s (auth_mode=%s)",
            settings.server_address,
            settings.auth_mode,
        )
        try:
            app.state.dir_client = build_client(settings)
            logger.info("Directory client initialised successfully.")
        except Exception as exc:
            logger.error("Failed to initialise Directory client: %s", exc)
            app.state.dir_client = None

    # 2. Azure AI Foundry configuration
    app.state.foundry_project_endpoint = settings.foundry_project_endpoint
    app.state.foundry_publish_to_routing = settings.foundry_publish_to_routing

    if settings.foundry_project_endpoint:
        try:
            app.state.azure_credential = _build_azure_credential(settings)
            logger.info(
                "Azure AI Foundry credential configured (endpoint=%s, auth_mode=%s)",
                settings.foundry_project_endpoint,
                "token" if settings.foundry_access_token else settings.foundry_auth_mode,
            )
        except Exception as exc:
            logger.error("Failed to build Azure credential: %s", exc)
            app.state.azure_credential = None
    else:
        app.state.azure_credential = None

    # 3. Auto-sync scheduler (if enabled)
    if settings.foundry_auto_sync_enabled and settings.foundry_project_endpoint:
        interval_sec = settings.effective_foundry_sync_interval_seconds
        start_auto_sync(
            app.state,
            interval_seconds=interval_sec,
        )
        logger.info(
            "Azure AI Foundry auto-sync enabled (interval=%ds).",
            interval_sec,
        )

    yield

    # Shutdown
    stop_auto_sync()
    client = getattr(app.state, "dir_client", None)
    if client and hasattr(client, "close"):
        client.close()
    logger.info("Service shut down cleanly.")


# =========================================================================== #
# App factory
# =========================================================================== #

def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_title,
        description=settings.app_description,
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # Enterprise CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Enterprise Correlation ID & Security Headers Middleware
    @app.middleware("http")
    async def enterprise_security_and_tracing_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:16]}"
        request.state.request_id = request_id
        t0 = time.perf_counter()

        # Enterprise API Key Authentication (if enabled)
        cfg = get_settings()
        if cfg.api_key_enabled and cfg.api_key:
            path = request.url.path
            exempt_prefixes = ["/health", "/docs", "/redoc", "/openapi.json", "/ui", "/assets"]
            if not any(path.startswith(p) for p in exempt_prefixes):
                provided_key = request.headers.get("X-API-Key")
                if not provided_key:
                    auth_hdr = request.headers.get("Authorization", "")
                    if auth_hdr.startswith("Bearer "):
                        provided_key = auth_hdr[7:]
                if provided_key != cfg.api_key:
                    return JSONResponse(
                        status_code=401,
                        content={"detail": "Unauthorized: Invalid or missing enterprise API Key."},
                        headers={"X-Request-ID": request_id},
                    )

        response = await call_next(request)

        duration = round((time.perf_counter() - t0) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time-Ms"] = str(duration)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    # Routers
    app.include_router(store.router)
    app.include_router(routing.router)
    app.include_router(search.router)
    app.include_router(naming.router)
    app.include_router(signing.router)
    app.include_router(events.router)
    app.include_router(foundry.router)
    app.include_router(agentgym.router)
    app.include_router(federation.router)
    app.include_router(observability.router)

    # Kubernetes Liveness Probe
    @app.get("/health/live", tags=["Health"], include_in_schema=True)
    async def liveness_probe() -> dict[str, str]:
        return {"status": "alive", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

    # Kubernetes Readiness Probe
    @app.get("/health/ready", tags=["Health"], include_in_schema=True)
    async def readiness_probe(request: Request) -> JSONResponse:
        storage_health = get_deep_health_checks()
        ready = storage_health.get("healthy", True)
        return JSONResponse(
            status_code=200 if ready else 503,
            content={
                "status": "ready" if ready else "degraded",
                "storage": storage_health,
                "grpc_client": getattr(request.app.state, "dir_client", None) is not None,
            },
        )

    # Enterprise Deep Health Check
    @app.get("/health", response_model=HealthResponse, tags=["Health"])
    async def health(request: Request) -> Any:
        cfg = get_settings()
        client_ok = getattr(request.app.state, "dir_client", None) is not None
        storage_status = get_storage_status()
        foundry_ok = getattr(request.app.state, "azure_credential", None) is not None
        return HealthResponse(
            status="healthy" if client_ok else "degraded",
            server_address=cfg.server_address,
            auth_mode=cfg.auth_mode,
            postgres=storage_status.get("postgres", "not_configured"),
            redis=storage_status.get("redis", "not_configured"),
            foundry="connected" if foundry_ok else "not_configured",
            observability="active" if cfg.observe_enabled else "disabled",
        )

    # Root
    @app.get("/", include_in_schema=False)
    async def root(request: Request):
        if "text/html" in request.headers.get("accept", ""):
            return RedirectResponse(url="/ui/")
        return JSONResponse(
            {
                "service": "Agntcy Directory Service",
                "ui": "/ui/",
                "docs": "/docs",
                "health": "/health",
                "foundry_sync": "/foundry/sync/status",
                "observability": "/observability/metrics",
            }
        )

    # Global Uncaught Exception Handler
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "unknown")
        logger.error("Unhandled server exception [request_id=%s]: %s", request_id, exc, exc_info=True)
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal Server Error. Please contact system administrator.",
                "request_id": request_id,
            },
            headers={"X-Request-ID": request_id},
        )

    # Mount UI static build if available
    from pathlib import Path
    from fastapi.staticfiles import StaticFiles

    ui_candidates = [
        Path(__file__).resolve().parent.parent.parent / "agntcy-directory-ui" / "dist",
        Path(__file__).resolve().parent.parent / "dist",
        Path("/app/dist"),
        Path("dist"),
    ]
    ui_dist = next((p for p in ui_candidates if p.exists() and (p / "index.html").exists()), None)
    if ui_dist:
        app.mount("/ui", StaticFiles(directory=str(ui_dist), html=True), name="ui")
        assets_dir = ui_dist / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")
        logger.info("Mounted production UI static distribution from %s", ui_dist)

    return app


app = create_app()
