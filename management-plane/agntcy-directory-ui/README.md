# Agntcy Directory Service — React + MUI Control Plane

A modern, responsive web console built with **React 19**, **TypeScript**, **Vite**, and **Material UI (MUI)** covering all endpoints and services of the Agntcy Directory Service and Microsoft Azure AI Foundry sync.

---

## Features & Screens

1. **Dashboard & Health (`/`)**:
   - Live Directory Server connectivity, gRPC auth mode, and cluster address.
   - Foundry auto-sync scheduler state & next run time.
   - Quick "Sync Foundry Now" button and quick-access navigation cards.

2. **Microsoft Azure AI Foundry Synchronization (`/foundry`)**:
   - **Auto-Sync Scheduler**: Start, Stop, Pause, Resume, and configure interval in minutes.
   - **Manual Sync**: Trigger on-demand pull with "Force sync" and "Publish to Routing" checkboxes.
   - **Sync Ledger Table**: Real-time inspection of synced agents, CIDs, SHA-256 content hashes, and timestamps, plus a "Clear Ledger" button.
   - **Live Foundry Preview**: Direct real-time query of agents in Azure AI Foundry with model, capabilities, tools, and IDs.
   - **Event Grid Webhook**: Displays endpoint URL and provides a "Simulate Webhook Call" button.

3. **Store & OASF Records (`/store`)**:
   - **Push Record**: Interactive JSON editor pre-loaded with an OASF agent template.
   - **Pull Record**: Retrieve full JSON record documents by CID.
   - **Lookup Metadata**: Inspect lightweight record headers without downloading content.
   - **Delete Record**: Permanently remove records by CID.

4. **Routing Layer (`/routing`)**:
   - **Publish / Unpublish**: Broadcast CIDs to the routing table or remove them.
   - **List Routing Table**: Filter routing entries by Skill, Locator, Module, or Domain.
   - **Search Routing**: Match agent capabilities across the distributed routing mesh.

5. **Search Engine (`/search`)**:
   - **Search CIDs**: Lightweight query returning CIDs filtered by Version pattern (`v1.*`), Annotation (`env:prod`), Skill Name, Domain, or Author.
   - **Search Records**: Full-text semantic search returning complete OASF records with formatted JSON inspection.

6. **Naming & Attestation (`/naming`)**:
   - Resolve package name and version to its immutable CID.
   - Inspect cryptographic attestation and SPIFFE / OIDC verification info.

7. **Signing & Verification (`/signing`)**:
   - Sign records locally via the `dirctl` CLI.
   - Verify signatures remotely over gRPC.

8. **Live Event Stream (`/events`)**:
   - Real-time Server-Sent Events (SSE) streaming console from `/events/listen`.
   - Controls to pause/resume stream, clear logs, and copy event payloads.

---

## Quick Start (Development)

```bash
cd agntcy-directory-ui

# Install dependencies (if not already installed)
npm install

# Start Vite dev server with proxy to FastAPI on :8000
npm run dev
```

The UI will be available at **http://localhost:3000** with automatic hot-module reloading and API proxying to `http://localhost:8000`.

---

## Production Build & FastAPI Embedding

```bash
cd agntcy-directory-ui
npm run build
```

Once built, the production bundle in `dist/` is **automatically mounted by the FastAPI backend** at:
**http://localhost:8000/ui**
