# Agntcy Directory Service

A **FastAPI + Uvicorn** REST wrapper around the [agntcy-dir Python SDK](https://github.com/agntcy/dir-sdk-python).

## Features

| Group | Endpoints |
|-------|-----------|
| **Store** | `POST /store/push` · `POST /store/pull` · `POST /store/lookup` · `DELETE /store/delete` |
| **Routing** | `POST /routing/publish` · `POST /routing/unpublish` · `POST /routing/list` · `POST /routing/search` |
| **Search** | `POST /search/records` · `POST /search/cids` |
| **Naming** | `POST /naming/resolve` · `POST /naming/verification-info` |
| **Signing** | `POST /signing/sign` · `POST /signing/verify` |
| **Events** | `GET /events/listen` (SSE stream) |
| **Microsoft Foundry Sync** | `POST /foundry/sync` (manual) · `GET /foundry/sync/status` · `POST /foundry/sync/start` · `POST /foundry/sync/stop` · `POST /foundry/sync/pause` · `POST /foundry/sync/resume` · `GET/DELETE /foundry/sync/ledger` · `GET /foundry/agents` |
| **Health** | `GET /health` |

## Quick start

### 1 — Prerequisites

* [uv](https://github.com/astral-sh/uv) >= 0.4
* Python 3.12+
* A running Directory server — see [Quickstart](https://dir.agntcy.org/latest/dir/dir-quickstart/)
* (Optional) `dirctl` binary on PATH for signing operations

### 2 — Install

**Using `uv` (Recommended):**
```bash
cd agntcy-directory-service
uv sync
```

**Or using standard `pip`:**
```bash
cd agntcy-directory-service
pip install -r requirements.txt
```

### 3 — Configure

```bash
cp .env.example .env
# Edit .env to set DIRECTORY_CLIENT_SERVER_ADDRESS etc.
```

### 4 — Run

```bash
# Default (localhost:8000)
uv run main.py

# Custom host/port with hot-reload
uv run main.py --host 0.0.0.0 --port 8080 --reload
```

Open **http://localhost:8000/docs** for the interactive Swagger UI.
Open **http://localhost:8000/ui** for the React + Material UI Control Plane.

## Web Control Plane (React + Material UI)

A full-featured React 19 + TypeScript + MUI dashboard is located in `agntcy-directory-ui/`.

* **Development mode**:
  ```bash
  cd ../agntcy-directory-ui
  npm run dev
  # → http://localhost:3000 (proxies API calls to :8000)
  ```
* **Production**: Once built via `npm run build`, FastAPI automatically mounts it at **http://localhost:8000/ui**.

## Configuration

All settings can be supplied via `.env` or environment variables.

| Env var | Default | Description |
|---------|---------|-------------|
| `DIRECTORY_CLIENT_SERVER_ADDRESS` | `localhost:8888` | gRPC endpoint |
| `DIRECTORY_CLIENT_AUTH_MODE` | `insecure` | `insecure`, `tls`, `x509`, `jwt`, or `oidc` |
| `DIRCTL_PATH` | — | Path to `dirctl` binary |
| `DIRECTORY_CLIENT_TLS_CA_FILE` | — | CA certificate |
| `DIRECTORY_CLIENT_TLS_CERT_FILE` | — | Client certificate |
| `DIRECTORY_CLIENT_TLS_KEY_FILE` | — | Client private key |
| `DIRECTORY_CLIENT_SPIFFE_SOCKET_PATH` | — | SPIRE workload API socket |
| `DIRECTORY_CLIENT_JWT_AUDIENCE` | — | JWT audience |
| `DIRECTORY_CLIENT_OIDC_ISSUER` | — | OIDC issuer URL |
| `DIRECTORY_CLIENT_OIDC_CLIENT_ID` | — | OIDC client ID |
| `DIRECTORY_CLIENT_AUTH_TOKEN` | — | Pre-issued Bearer token |
| `DIRCTL_IMAGE` | — | Docker image for dirctl |
| `PORT` | `8000` | Uvicorn listen port |
| `HOST` | `0.0.0.0` | Uvicorn listen address |
| `LOG_LEVEL` | `info` | Uvicorn log level |
| `DEBUG` | `false` | Enable hot-reload |

## API examples

### Push an agent record

```bash
curl -X POST http://localhost:8000/store/push \
  -H "Content-Type: application/json" \
  -d '{
    "records": [{
      "name": "my-agent",
      "version": "v1.0.0",
      "schema_version": "1.1.0",
      "description": "Example agent",
      "authors": ["AGNTCY"]
    }]
  }'
# Response: {"cids":["bafy..."]}
```

### Search by version

```bash
curl -X POST http://localhost:8000/search/cids \
  -H "Content-Type: application/json" \
  -d '{
    "queries": [{"type": "RECORD_QUERY_TYPE_VERSION", "value": "v1.*"}],
    "limit": 5
  }'
```

### Publish to routing layer

```bash
curl -X POST http://localhost:8000/routing/publish \
  -H "Content-Type: application/json" \
  -d '{"cids": ["bafy..."]}'
```

### Stream events (SSE)

```bash
curl -N http://localhost:8000/events/listen
```

## Production Deployment

### Docker Compose
Run the entire production stack (FastAPI directory service, PostgreSQL, Redis, OpenTelemetry Collector, ClickHouse, Grafana, and Directory Server):

```bash
docker compose up -d
```

### Standalone Production Run
```bash
uv run main.py --host 0.0.0.0 --port 8000
```

## Project structure

```
agntcy-directory-service/
├── app/
│   ├── main.py           # FastAPI app + lifespan + security middleware
│   ├── config.py         # Pydantic enterprise configuration settings
│   ├── client_factory.py # agntcy-dir Client builder
│   ├── dependencies.py   # FastAPI DirClient dependency
│   ├── evaluation.py     # Evaluation metrics engine
│   ├── foundry_sync.py   # Azure AI Foundry sync engine
│   ├── observability.py  # OpenTelemetry & MAS trace engine
│   ├── scheduler.py      # APScheduler background sync job
│   ├── schemas.py        # Pydantic request/response models
│   ├── storage.py        # PostgreSQL & Redis persistence layer
│   └── routers/
│       ├── events.py     # SSE stream
│       ├── federation.py # Federation synchronization
│       ├── foundry.py    # Azure AI Foundry sync endpoints
│       ├── naming.py     # Identity & naming resolution
│       ├── observability.py # MAS observability & traces
│       ├── routing.py    # Routing publish/search
│       ├── search.py     # Global CID and record search
│       ├── signing.py    # Cryptographic signing & verification
│       └── store.py      # Store push, pull, lookup, delete
├── deploy/
│   └── otel-collector.yaml # Production OpenTelemetry collector config
├── Dockerfile            # Multi-stage production container build
├── docker-compose.yml    # Enterprise multi-service orchestration
├── main.py               # Production CLI entrypoint
├── .env.example          # Environment variable template
└── pyproject.toml        # Dependencies and project metadata
```

## License

Apache-2.0

