# AgentGym Enterprise

Generalized multi-step agent evaluation and prompt-optimization engine using pluggable **Environment Packs**.

## Architecture

- **Generic Engine (`agentgym_enterprise/`):**
  - `pack.py`: Client-agnostic `EnvironmentPack` contract (`tools`, `reset`, `call_tool`, `grade`) and `PackRegistry`.
  - `tool_router.py` & `environment.py`: Multi-step tool-calling loop, JSON Schema validation, read/write permission guard, and `max_turns` cutoff.
  - `manager.py` & `server.py`: Isolated session lifecycle (`/create`, `/reset`, `/observation`, `/step`, `/close`).
  - `client.py` & `evaluation.py`: `InProcessEnvClient`, `HttpEnvClient`, and `MultiStepEvaluator`.
  - `llm.py`, `config.py`, `optimizer.py`, `optimize.py`: OpenAI/Azure/Gateway model wrapper and non-regressing `PromptOptimizer` (`train` / `validation` / `final_test`).
  - `demo.py` & `static/demo.html`: Browser viewer at `/demo` for simulated demos, live runs, and zero-cost replays.
  - `api_v1.py`: Control Plane integration API (`/v1/packs`, `/v1/packs/{pack_id}/check-fit`, `/v1/eval/runs` with optional `callback_url` webhook, `/v1/eval/runs/{run_id}`).
- **First Sample Pack (`agentgym_enterprise/packs/airline_sample/`):**
  - Fictional *SampleAir* pack (`data.json` with 50 bookings, 24 flights, 5 policies; 6 mock tools; 12 scenarios across `8 train / 2 validation / 2 final_test` + deterministic trajectory grader).

## Quick Start

From `C:\TTH_CTO_Projects\AgentGym Enterprise` (or from anywhere via `run_server.py`), launch the server:

```powershell
cd "C:\TTH_CTO_Projects\AgentGym Enterprise"
python -m agentgym_enterprise.launch --host 127.0.0.1 --port 36020
```

Or from any folder without `pip install`:

```powershell
python "C:\TTH_CTO_Projects\AgentGym Enterprise\run_server.py" --host 127.0.0.1 --port 36020
```

Open `http://127.0.0.1:36020/demo`:
- Click **Run Simulated Demo (Free)** to watch the full multi-step tool loop and prompt optimization with zero API keys.
- Copy `.env.example` to `.env` with your model credentials to use **Run Live (LLM)** or the CLI:

```powershell
python -m agentgym_enterprise.optimize --pack airline_sample --iterations 2
```

## Tests

```powershell
python -m unittest discover -s tests -v
```
