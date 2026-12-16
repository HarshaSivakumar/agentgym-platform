from __future__ import annotations

import threading
from dataclasses import dataclass

from .environment import GenericGymEnvironment
from .pack import PackRegistry


@dataclass
class _Session:
    environment: GenericGymEnvironment
    lock: threading.Lock


class EnvironmentManager:
    """Thread-safe session manager for isolated EnvironmentPack runs."""

    def __init__(self, registry: PackRegistry) -> None:
        self._registry = registry
        self._next_id = 0
        self._sessions: dict[int, _Session] = {}
        self._lock = threading.Lock()

    @property
    def registry(self) -> PackRegistry:
        return self._registry

    def create(self, pack_id: str) -> dict[str, int | str]:
        pack = self._registry.get(pack_id)
        environment = GenericGymEnvironment(pack)
        with self._lock:
            session_id = self._next_id
            self._next_id += 1
            self._sessions[session_id] = _Session(environment, threading.Lock())
        return {"id": session_id, "data_len": len(environment), "pack_id": pack_id}

    def _session(self, session_id: int) -> _Session:
        with self._lock:
            session = self._sessions.get(session_id)
        if session is None:
            raise KeyError(f"Unknown environment id: {session_id}")
        return session

    def reset(self, session_id: int, data_idx: int) -> dict[str, object]:
        session = self._session(session_id)
        with session.lock:
            return session.environment.reset(data_idx)

    def observe(self, session_id: int) -> dict[str, object]:
        session = self._session(session_id)
        with session.lock:
            return session.environment.observe()

    def step(self, session_id: int, action: str) -> dict[str, object]:
        session = self._session(session_id)
        with session.lock:
            return session.environment.step(action)

    def close(self, session_id: int) -> dict[str, bool]:
        with self._lock:
            session = self._sessions.pop(session_id, None)
        if session is None:
            return {"closed": False}
        with session.lock:
            session.environment.close()
        return {"closed": True}
