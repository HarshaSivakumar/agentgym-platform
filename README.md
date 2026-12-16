# AgentGym Platform

Combined workspace containing **AgentGym Enterprise** (synthetic evaluation & prompt-optimization engine) and the **Agncy Zeep Management Plane** (FastAPI control plane + React Studio UI).

## Structure

- `agentgym-enterprise/` — Environment packs (`airline_sample`, `klm_sample` with 50 bookings, 24 flights, 6 policies, 7 tools, and 12 scenarios), `/v1/*` evaluation & optimization API, and demo viewer.
- `management-plane/agntcy-directory-service/` — FastAPI backend integrating with AgentGym Enterprise (`/agentgym/*`), Azure AI Foundry sync, routing, and directory storage.
- `management-plane/agntcy-directory-ui/` — React + MUI Studio UI (`View 1` executive view and `View 2` full engineering view).

## Local Quick Start

1. **Start AgentGym Enterprise** (configure `agentgym-enterprise/.env` with your Azure OpenAI or OpenAI key first):
   ```bash
   cd agentgym-enterprise
   python run_server.py --host 127.0.0.1 --port 36020
   ```

2. **Build Management Plane UI**:
   ```bash
   cd management-plane/agntcy-directory-ui
   npm install
   npm run build
   ```

3. **Start Management Plane Backend** (configure `.env` from `.env.example`):
   ```bash
   cd management-plane/agntcy-directory-service
   python main.py --host 127.0.0.1 --port 8000
   ```

Open `http://127.0.0.1:8000/ui/`.
