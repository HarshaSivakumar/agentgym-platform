from __future__ import annotations

from typing import Any, Protocol

import requests
from requests.exceptions import RequestException

from .environment import GenericGymEnvironment
from .pack import EnvironmentPack


class EnvClient(Protocol):
    """Unified environment client interface shared by HTTP and in-process runners."""

    def __len__(self) -> int: ...

    def reset(self, idx: int) -> dict[str, Any]: ...

    def observe(self) -> dict[str, Any]: ...

    def step(self, action: str) -> dict[str, Any]: ...

    def close(self) -> dict[str, Any]: ...


class HttpEnvClient:
    """HTTP client for a running AgentGym Enterprise FastAPI server."""

    def __init__(
        self,
        env_server_base: str,
        pack_id: str,
        timeout: float = 30.0,
    ) -> None:
        self.env_server_base = env_server_base.rstrip("/")
        self.pack_id = pack_id
        self.timeout = timeout

        response = requests.post(
            f"{self.env_server_base}/create",
            json={"pack_id": pack_id},
            timeout=self.timeout,
        )
        if response.status_code != 200:
            raise RequestException(f"Failed to create session for '{pack_id}': {response.text}")
        payload = response.json()
        self.env_id = int(payload["id"])
        self.data_len = int(payload["data_len"])

    def __len__(self) -> int:
        return self.data_len

    def reset(self, idx: int) -> dict[str, Any]:
        response = requests.post(
            f"{self.env_server_base}/reset",
            json={"id": self.env_id, "data_idx": idx},
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def observe(self) -> dict[str, Any]:
        response = requests.get(
            f"{self.env_server_base}/observation",
            params={"id": self.env_id},
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def step(self, action: str) -> dict[str, Any]:
        response = requests.post(
            f"{self.env_server_base}/step",
            json={"id": self.env_id, "action": action},
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def close(self) -> dict[str, Any]:
        response = requests.post(
            f"{self.env_server_base}/close",
            json={"id": self.env_id},
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()


class InProcessEnvClient:
    """In-process client wrapping GenericGymEnvironment without network overhead."""

    def __init__(self, pack: EnvironmentPack) -> None:
        self._env = GenericGymEnvironment(pack)

    def __len__(self) -> int:
        return len(self._env)

    def reset(self, idx: int) -> dict[str, Any]:
        return self._env.reset(idx)

    def observe(self) -> dict[str, Any]:
        return self._env.observe()

    def step(self, action: str) -> dict[str, Any]:
        return self._env.step(action)

    def close(self) -> dict[str, Any]:
        self._env.close()
        return {"closed": True}
