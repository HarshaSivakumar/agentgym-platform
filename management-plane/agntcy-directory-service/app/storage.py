# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
Storage & persistence layer for AGNTCY Enterprise Directory Service.

Supports:
1. PostgreSQL (via SQLAlchemy + Psycopg3) for relational ledger and observability storage.
2. Redis (via redis-py) for distributed cache, live sessions, and fast lookups.
3. In-memory fallback when neither is configured or reachable.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from app.config import get_settings

logger = logging.getLogger(__name__)

# Fallback in-memory storage
_IN_MEMORY_LEDGER: dict[str, dict[str, str]] = {}
_IN_MEMORY_SESSIONS: dict[str, dict[str, Any]] = {}
_IN_MEMORY_RECORDS: dict[str, dict[str, Any]] = {}
_IN_MEMORY_PUBLISHED: set[str] = set()
_IN_MEMORY_REFERRERS: dict[str, list[dict[str, Any]]] = {}
_IN_MEMORY_PUBLICATIONS: dict[str, dict[str, Any]] = {}
_IN_MEMORY_SYNCS: dict[str, dict[str, Any]] = {}
_IN_MEMORY_EVENT_QUEUE: list[dict[str, Any]] = []
_IN_MEMORY_FOUNDRY_AUDIT: list[dict[str, Any]] = []
_IN_MEMORY_AGENTGYM_RUNS: dict[str, dict[str, Any]] = {}

# PostgreSQL state
_pg_engine = None
_pg_session_factory = None
_pg_status: str = "uninitialized"

# Redis state
_redis_client = None
_redis_status: str = "uninitialized"


# =========================================================================== #
# SQLAlchemy Models
# =========================================================================== #

try:
    from sqlalchemy import Boolean, Column, Float, Integer, String, Text, create_engine, text
    from sqlalchemy.orm import declarative_base, sessionmaker

    Base = declarative_base()

    class FoundrySyncLedgerModel(Base):
        __tablename__ = "foundry_sync_ledger"

        agent_id = Column(String(255), primary_key=True)
        name = Column(String(255), nullable=False)
        cid = Column(String(255), nullable=False)
        hash = Column(String(64), nullable=False)
        synced_at = Column(String(64), nullable=False)
        metadata_json = Column(Text, default="{}")

    class MasSessionModel(Base):
        __tablename__ = "mas_sessions"

        session_id = Column(String(255), primary_key=True)
        workflow_name = Column(String(255), nullable=False)
        status = Column(String(64), default="completed")
        start_time = Column(String(64), nullable=True)
        end_time = Column(String(64), nullable=True)
        duration_ms = Column(Float, default=0.0)
        error_count = Column(Integer, default=0)
        prompt_tokens = Column(Integer, default=0)
        completion_tokens = Column(Integer, default=0)
        total_tokens = Column(Integer, default=0)
        estimated_cost_usd = Column(Float, default=0.0)
        overall_score = Column(Float, default=0.0)
        grade = Column(String(64), default="UNKNOWN")
        input_task = Column(Text, nullable=True)
        output_summary = Column(Text, nullable=True)
        agents_json = Column(Text, default="[]")
        handoff_sequence_json = Column(Text, default="[]")
        spans_json = Column(Text, default="[]")
        evaluation_json = Column(Text, default="{}")

    class OasfRecordModel(Base):
        __tablename__ = "oasf_records"

        cid = Column(String(255), primary_key=True)
        name = Column(String(255), nullable=False)
        version = Column(String(64), default="v1.0.0")
        created_at = Column(String(64), nullable=True)
        record_json = Column(Text, nullable=False)
        is_published = Column(Integer, default=1)

    class FoundryAuditLogModel(Base):
        __tablename__ = "foundry_audit_logs"

        audit_id = Column(String(64), primary_key=True)
        timestamp = Column(String(64), nullable=False, index=True)
        action = Column(String(64), nullable=False, index=True)
        trigger = Column(String(64), default="system")
        status = Column(String(32), default="success")
        agent_id = Column(String(255), nullable=True, index=True)
        agent_name = Column(String(255), nullable=True)
        cid = Column(String(255), nullable=True)
        previous_cid = Column(String(255), nullable=True)
        summary = Column(Text, default="")
        changes_json = Column(Text, default="{}")
        details_json = Column(Text, default="{}")

    class AgentGymRunModel(Base):
        __tablename__ = "agentgym_eval_runs"

        run_id = Column(String(64), primary_key=True)
        pack_id = Column(String(128), nullable=False, index=True)
        agent_id = Column(String(255), nullable=True, index=True)
        agent_name = Column(String(255), nullable=False, index=True)
        mode = Column(String(32), default="evaluate")
        status = Column(String(32), default="queued", index=True)
        passed_tasks = Column(Integer, default=0)
        total_tasks = Column(Integer, default=0)
        meets_threshold = Column(Boolean, default=False)
        accepted = Column(Boolean, default=False)
        selected_prompt = Column(Text, default="")
        created_at = Column(String(64), nullable=False, index=True)
        updated_at = Column(String(64), nullable=False, index=True)
        payload_json = Column(Text, default="{}")

except ImportError:
    Base = None
    FoundrySyncLedgerModel = None
    MasSessionModel = None
    OasfRecordModel = None
    FoundryAuditLogModel = None
    AgentGymRunModel = None


# =========================================================================== #
# Initialization Helpers
# =========================================================================== #

def _init_postgres():
    """Attempt connecting to PostgreSQL if DATABASE_URL or POSTGRES_* settings exist."""
    global _pg_engine, _pg_session_factory, _pg_status

    settings = get_settings()
    db_url = settings.effective_database_url

    if not db_url:
        _pg_status = "not_configured"
        return

    try:
        # Production connection pool settings with pre-ping validation
        engine = create_engine(
            db_url,
            pool_pre_ping=True,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout,
            connect_args={"connect_timeout": 3},
        )
        if Base is not None:
            Base.metadata.create_all(engine)
        _pg_engine = engine
        _pg_session_factory = sessionmaker(bind=engine)
        _pg_status = "connected"
        logger.info("Successfully connected to PostgreSQL database at %s", db_url.split("@")[-1])
    except Exception as exc:
        _pg_status = f"error: {exc}"
        logger.warning("PostgreSQL connection failed (%s); falling back to in-memory/redis storage.", exc)


def _init_redis():
    """Attempt connecting to Redis if REDIS_URL or REDIS_* settings exist."""
    global _redis_client, _redis_status

    settings = get_settings()
    redis_url = settings.effective_redis_url

    if not redis_url:
        _redis_status = "not_configured"
        return

    try:
        import redis
        client = redis.Redis.from_url(
            redis_url,
            socket_connect_timeout=2.0,
            socket_timeout=2.0,
            decode_responses=True,
        )
        client.ping()
        _redis_client = client
        _redis_status = "connected"
        logger.info("Successfully connected to Redis cache at %s", redis_url.split("@")[-1])
    except Exception as exc:
        _redis_status = f"error: {exc}"
        logger.warning("Redis connection failed (%s); falling back to in-memory storage.", exc)


def init_storage():
    """Initialize all configured persistence backends."""
    _init_postgres()
    _init_redis()


def get_storage_status() -> dict[str, str]:
    """Return health/connection status of PostgreSQL and Redis."""
    global _pg_status, _redis_status
    if _pg_status == "uninitialized":
        _init_postgres()
    if _redis_status == "uninitialized":
        _init_redis()

    backend = "in_memory"
    if _pg_status == "connected":
        backend = "postgresql"
    elif _redis_status == "connected":
        backend = "redis"

    return {
        "postgres": _pg_status,
        "redis": _redis_status,
        "active_backend": backend,
    }


# =========================================================================== #
# Unified Ledger CRUD Operations
# =========================================================================== #

def _hydrate_ledger_entry(
    base: dict[str, Any], metadata_raw: str | None = None
) -> dict[str, Any]:
    """Merge persisted JSON metadata into a ledger entry dict."""
    entry: dict[str, Any] = {}
    if metadata_raw:
        try:
            parsed = json.loads(metadata_raw)
            if isinstance(parsed, dict):
                entry.update(parsed)
        except Exception:
            pass
    entry.update(base)
    return entry


def save_ledger_entry(agent_id: str, entry: dict[str, Any]) -> None:
    """Save or update a synced agent entry across available backends."""
    # 1. Update in-memory
    _IN_MEMORY_LEDGER[agent_id] = dict(entry)

    # 2. Update Redis if connected
    if _redis_client is not None and _redis_status == "connected":
        try:
            _redis_client.hset(
                f"foundry:ledger:{agent_id}",
                mapping={
                    "cid": str(entry.get("cid", "")),
                    "hash": str(entry.get("hash", "")),
                    "synced_at": str(entry.get("synced_at", "")),
                    "name": str(entry.get("name", "")),
                    "metadata_json": json.dumps(entry, default=str),
                },
            )
            _redis_client.sadd("foundry:ledger:ids", agent_id)
        except Exception as exc:
            logger.warning("Failed to write ledger entry to Redis: %s", exc)

    # 3. Update PostgreSQL if connected
    if _pg_session_factory is not None and _pg_status == "connected" and FoundrySyncLedgerModel is not None:
        session = _pg_session_factory()
        try:
            record = session.get(FoundrySyncLedgerModel, agent_id)
            if not record:
                record = FoundrySyncLedgerModel(
                    agent_id=agent_id,
                    name=entry.get("name", agent_id),
                    cid=entry.get("cid", ""),
                    hash=entry.get("hash", ""),
                    synced_at=entry.get("synced_at", ""),
                    metadata_json=json.dumps(entry, default=str),
                )
                session.add(record)
            else:
                record.name = entry.get("name", agent_id)
                record.cid = entry.get("cid", "")
                record.hash = entry.get("hash", "")
                record.synced_at = entry.get("synced_at", "")
                record.metadata_json = json.dumps(entry, default=str)
            session.commit()
        except Exception as exc:
            session.rollback()
            logger.warning("Failed to write ledger entry to PostgreSQL: %s", exc)
        finally:
            session.close()


def get_ledger_entry(agent_id: str) -> dict[str, Any] | None:
    """Retrieve a ledger entry by Foundry agent ID."""
    # 1. Check in-memory first for ultra-fast lookup
    if agent_id in _IN_MEMORY_LEDGER:
        return _IN_MEMORY_LEDGER[agent_id]

    # 2. Check Redis
    if _redis_client is not None and _redis_status == "connected":
        try:
            data = _redis_client.hgetall(f"foundry:ledger:{agent_id}")
            if data:
                metadata_raw = data.pop("metadata_json", None)
                entry = _hydrate_ledger_entry(data, metadata_raw)
                _IN_MEMORY_LEDGER[agent_id] = entry
                return entry
        except Exception as exc:
            logger.warning("Failed to read ledger entry from Redis: %s", exc)

    # 3. Check PostgreSQL
    if _pg_session_factory is not None and _pg_status == "connected" and FoundrySyncLedgerModel is not None:
        session = _pg_session_factory()
        try:
            record = session.get(FoundrySyncLedgerModel, agent_id)
            if record:
                entry = _hydrate_ledger_entry(
                    {
                        "cid": record.cid,
                        "hash": record.hash,
                        "synced_at": record.synced_at,
                        "name": record.name,
                    },
                    record.metadata_json,
                )
                _IN_MEMORY_LEDGER[agent_id] = entry
                return entry
        except Exception as exc:
            logger.warning("Failed to read ledger entry from PostgreSQL: %s", exc)
        finally:
            session.close()

    return None


def get_all_ledger_entries() -> dict[str, dict[str, Any]]:
    """Retrieve all synced entries from PostgreSQL, Redis, or in-memory."""
    # 1. PostgreSQL preferred for full ledger
    if _pg_session_factory is not None and _pg_status == "connected" and FoundrySyncLedgerModel is not None:
        session = _pg_session_factory()
        try:
            records = session.query(FoundrySyncLedgerModel).all()
            result = {
                r.agent_id: _hydrate_ledger_entry(
                    {
                        "cid": r.cid,
                        "hash": r.hash,
                        "synced_at": r.synced_at,
                        "name": r.name,
                    },
                    r.metadata_json,
                )
                for r in records
            }
            _IN_MEMORY_LEDGER.clear()
            _IN_MEMORY_LEDGER.update(result)
            return result
        except Exception as exc:
            logger.warning("Failed to fetch all ledger entries from PostgreSQL: %s", exc)
        finally:
            session.close()

    # 2. Redis fallback
    if _redis_client is not None and _redis_status == "connected":
        try:
            ids = _redis_client.smembers("foundry:ledger:ids")
            result = {}
            for agent_id in ids:
                entry = _redis_client.hgetall(f"foundry:ledger:{agent_id}")
                if entry:
                    metadata_raw = entry.pop("metadata_json", None)
                    result[agent_id] = _hydrate_ledger_entry(entry, metadata_raw)
            _IN_MEMORY_LEDGER.clear()
            _IN_MEMORY_LEDGER.update(result)
            return result
        except Exception as exc:
            logger.warning("Failed to fetch all ledger entries from Redis: %s", exc)

    return dict(_IN_MEMORY_LEDGER)


def delete_ledger_entry(agent_id: str) -> None:
    """Remove a single agent entry from the ledger across in-memory, Redis, and PostgreSQL."""
    _IN_MEMORY_LEDGER.pop(agent_id, None)

    if _redis_client is not None and _redis_status == "connected":
        try:
            _redis_client.delete(f"foundry:ledger:{agent_id}")
            _redis_client.srem("foundry:ledger:ids", agent_id)
        except Exception as exc:
            logger.warning("Failed to delete ledger entry in Redis: %s", exc)

    if _pg_session_factory is not None and _pg_status == "connected" and FoundrySyncLedgerModel is not None:
        session = _pg_session_factory()
        try:
            session.query(FoundrySyncLedgerModel).filter_by(agent_id=agent_id).delete()
            session.commit()
        except Exception as exc:
            session.rollback()
            logger.warning("Failed to delete ledger entry in PostgreSQL: %s", exc)
        finally:
            session.close()


def clear_ledger_entries() -> None:
    """Clear all ledger entries across in-memory, Redis, and PostgreSQL."""
    _IN_MEMORY_LEDGER.clear()

    if _redis_client is not None and _redis_status == "connected":
        try:
            ids = _redis_client.smembers("foundry:ledger:ids")
            pipe = _redis_client.pipeline()
            for agent_id in ids:
                pipe.delete(f"foundry:ledger:{agent_id}")
            pipe.delete("foundry:ledger:ids")
            pipe.execute()
        except Exception as exc:
            logger.warning("Failed to clear ledger in Redis: %s", exc)

    if _pg_session_factory is not None and _pg_status == "connected" and FoundrySyncLedgerModel is not None:
        session = _pg_session_factory()
        try:
            session.query(FoundrySyncLedgerModel).delete()
            session.commit()
        except Exception as exc:
            session.rollback()
            logger.warning("Failed to clear ledger in PostgreSQL: %s", exc)
        finally:
            session.close()


# =========================================================================== #
# Observability & Evaluation Session Persistence (Enterprise)
# =========================================================================== #

def save_observability_session(session_data: dict[str, Any]) -> None:
    """Persist an observability execution session to memory, Redis, and PostgreSQL."""
    session_id = session_data.get("session_id")
    if not session_id:
        return

    # 1. In-memory
    _IN_MEMORY_SESSIONS[session_id] = dict(session_data)

    # 2. Redis
    if _redis_client is not None and _redis_status == "connected":
        try:
            _redis_client.set(
                f"mas:session:{session_id}",
                json.dumps(session_data, default=str),
                ex=86400 * 7,  # 7-day retention
            )
            _redis_client.lpush("mas:sessions:list", session_id)
            _redis_client.ltrim("mas:sessions:list", 0, 999)
        except Exception as exc:
            logger.warning("Failed to persist MAS session to Redis: %s", exc)

    # 3. PostgreSQL
    if _pg_session_factory is not None and _pg_status == "connected" and MasSessionModel is not None:
        session = _pg_session_factory()
        try:
            record = session.get(MasSessionModel, session_id)
            eval_data = session_data.get("evaluation") or {}
            metrics = eval_data.get("metrics") or {}

            if not record:
                record = MasSessionModel(
                    session_id=session_id,
                    workflow_name=session_data.get("workflow_name", "MAS Workflow"),
                    status=session_data.get("status", "completed"),
                    start_time=session_data.get("start_time"),
                    end_time=session_data.get("end_time"),
                    duration_ms=float(session_data.get("duration_ms", 0.0)),
                    error_count=int(session_data.get("error_count", 0)),
                    prompt_tokens=int(session_data.get("prompt_tokens", 0)),
                    completion_tokens=int(session_data.get("completion_tokens", 0)),
                    total_tokens=int(metrics.get("total_tokens", 0)),
                    estimated_cost_usd=float(metrics.get("estimated_cost_usd", 0.0)),
                    overall_score=float(eval_data.get("overall_score", 0.0)),
                    grade=str(eval_data.get("grade", "UNKNOWN")),
                    input_task=str(session_data.get("input_task", "")),
                    output_summary=str(session_data.get("output_summary", "")),
                    agents_json=json.dumps(session_data.get("agents", [])),
                    handoff_sequence_json=json.dumps(session_data.get("handoff_sequence", [])),
                    spans_json=json.dumps(session_data.get("spans", []), default=str),
                    evaluation_json=json.dumps(eval_data, default=str),
                )
                session.add(record)
            else:
                record.status = session_data.get("status", "completed")
                record.duration_ms = float(session_data.get("duration_ms", 0.0))
                record.evaluation_json = json.dumps(eval_data, default=str)
                record.spans_json = json.dumps(session_data.get("spans", []), default=str)
            session.commit()
        except Exception as exc:
            session.rollback()
            logger.warning("Failed to persist MAS session to PostgreSQL: %s", exc)
        finally:
            session.close()


def get_observability_session(session_id: str) -> dict[str, Any] | None:
    """Retrieve an observability session by ID from memory, Redis, or PostgreSQL."""
    # 1. In-memory check
    if session_id in _IN_MEMORY_SESSIONS:
        return _IN_MEMORY_SESSIONS[session_id]

    # 2. Redis check
    if _redis_client is not None and _redis_status == "connected":
        try:
            raw = _redis_client.get(f"mas:session:{session_id}")
            if raw:
                data = json.loads(raw)
                _IN_MEMORY_SESSIONS[session_id] = data
                return data
        except Exception as exc:
            logger.warning("Failed to fetch session from Redis: %s", exc)

    # 3. PostgreSQL check
    if _pg_session_factory is not None and _pg_status == "connected" and MasSessionModel is not None:
        session = _pg_session_factory()
        try:
            record = session.get(MasSessionModel, session_id)
            if record:
                data = {
                    "session_id": record.session_id,
                    "workflow_name": record.workflow_name,
                    "status": record.status,
                    "start_time": record.start_time,
                    "end_time": record.end_time,
                    "duration_ms": record.duration_ms,
                    "error_count": record.error_count,
                    "prompt_tokens": record.prompt_tokens,
                    "completion_tokens": record.completion_tokens,
                    "input_task": record.input_task,
                    "output_summary": record.output_summary,
                    "agents": json.loads(record.agents_json or "[]"),
                    "handoff_sequence": json.loads(record.handoff_sequence_json or "[]"),
                    "spans": json.loads(record.spans_json or "[]"),
                    "evaluation": json.loads(record.evaluation_json or "{}"),
                }
                _IN_MEMORY_SESSIONS[session_id] = data
                return data
        except Exception as exc:
            logger.warning("Failed to fetch session from PostgreSQL: %s", exc)
        finally:
            session.close()

    return None


def list_observability_sessions() -> list[dict[str, Any]]:
    """Return all stored observability sessions."""
    # 1. PostgreSQL if connected
    if _pg_session_factory is not None and _pg_status == "connected" and MasSessionModel is not None:
        session = _pg_session_factory()
        try:
            records = session.query(MasSessionModel).order_by(MasSessionModel.start_time.desc()).limit(100).all()
            if records:
                result = []
                for r in records:
                    entry = {
                        "session_id": r.session_id,
                        "workflow_name": r.workflow_name,
                        "status": r.status,
                        "start_time": r.start_time,
                        "end_time": r.end_time,
                        "duration_ms": r.duration_ms,
                        "agents": json.loads(r.agents_json or "[]"),
                        "loop_count": (json.loads(r.evaluation_json or "{}").get("metrics") or {}).get("loop_count", 0),
                        "overall_score": r.overall_score,
                        "grade": r.grade,
                    }
                    result.append(entry)
                return result
        except Exception as exc:
            logger.warning("Failed to list sessions from PostgreSQL: %s", exc)
        finally:
            session.close()

    # 2. Redis if connected
    if _redis_client is not None and _redis_status == "connected":
        try:
            session_ids = _redis_client.lrange("mas:sessions:list", 0, 99)
            if session_ids:
                result = []
                for sid in session_ids:
                    sdata = get_observability_session(sid)
                    if sdata:
                        eval_d = sdata.get("evaluation") or {}
                        result.append({
                            "session_id": sid,
                            "workflow_name": sdata.get("workflow_name", "MAS Workflow"),
                            "status": sdata.get("status", "completed"),
                            "start_time": sdata.get("start_time"),
                            "end_time": sdata.get("end_time"),
                            "duration_ms": sdata.get("duration_ms", 0.0),
                            "agents": sdata.get("agents", []),
                            "loop_count": (eval_d.get("metrics") or {}).get("loop_count", 0),
                            "overall_score": eval_d.get("overall_score", 0.0),
                            "grade": eval_d.get("grade", "UNKNOWN"),
                        })
                if result:
                    return result
        except Exception as exc:
            logger.warning("Failed to list sessions from Redis: %s", exc)

    # 3. Fallback to in-memory
    result = []
    for sid, sdata in _IN_MEMORY_SESSIONS.items():
        eval_d = sdata.get("evaluation") or {}
        result.append({
            "session_id": sid,
            "workflow_name": sdata.get("workflow_name", "MAS Workflow"),
            "status": sdata.get("status", "completed"),
            "start_time": sdata.get("start_time"),
            "end_time": sdata.get("end_time"),
            "duration_ms": sdata.get("duration_ms", 0.0),
            "agents": sdata.get("agents", []),
            "loop_count": (eval_d.get("metrics") or {}).get("loop_count", 0),
            "overall_score": eval_d.get("overall_score", 0.0),
            "grade": eval_d.get("grade", "UNKNOWN"),
        })
    return sorted(result, key=lambda x: str(x.get("start_time", "")), reverse=True)


def clear_observability_sessions() -> int:
    """Clear all observability traces across in-memory, Redis, and PostgreSQL."""
    count = len(_IN_MEMORY_SESSIONS)
    _IN_MEMORY_SESSIONS.clear()

    if _redis_client is not None and _redis_status == "connected":
        try:
            sids = _redis_client.lrange("mas:sessions:list", 0, -1)
            pipe = _redis_client.pipeline()
            for sid in sids:
                pipe.delete(f"mas:session:{sid}")
            pipe.delete("mas:sessions:list")
            pipe.execute()
        except Exception as exc:
            logger.warning("Failed to clear sessions in Redis: %s", exc)

    if _pg_session_factory is not None and _pg_status == "connected" and MasSessionModel is not None:
        session = _pg_session_factory()
        try:
            session.query(MasSessionModel).delete()
            session.commit()
        except Exception as exc:
            session.rollback()
            logger.warning("Failed to clear sessions in PostgreSQL: %s", exc)
        finally:
            session.close()

    return count


# =========================================================================== #
# Deep Health Probes (Kubernetes / Enterprise Readiness)
# =========================================================================== #

def get_deep_health_checks() -> dict[str, Any]:
    """Execute live ping tests against PostgreSQL and Redis to measure latency and availability."""
    status: dict[str, Any] = {
        "postgres": {"status": _pg_status, "latency_ms": None},
        "redis": {"status": _redis_status, "latency_ms": None},
        "healthy": True,
    }

    # Test PostgreSQL
    if _pg_session_factory is not None and _pg_status == "connected":
        session = _pg_session_factory()
        try:
            t0 = time.perf_counter()
            session.execute(text("SELECT 1"))
            latency = round((time.perf_counter() - t0) * 1000, 2)
            status["postgres"] = {"status": "connected", "latency_ms": latency}
        except Exception as exc:
            status["postgres"] = {"status": f"unhealthy: {exc}", "latency_ms": None}
            status["healthy"] = False
        finally:
            session.close()

    # Test Redis
    if _redis_client is not None and _redis_status == "connected":
        try:
            t0 = time.perf_counter()
            _redis_client.ping()
            latency = round((time.perf_counter() - t0) * 1000, 2)
            status["redis"] = {"status": "connected", "latency_ms": latency}
        except Exception as exc:
            status["redis"] = {"status": f"unhealthy: {exc}", "latency_ms": None}
            status["healthy"] = False

    return status


# =========================================================================== #
# Embedded OASF Record & Routing Persistence (Standalone Fallback for 8888)
# =========================================================================== #

def save_oasf_record(cid: str, record_data: dict[str, Any]) -> None:
    """Save an OASF record across in-memory cache, Redis, and PostgreSQL."""
    _IN_MEMORY_RECORDS[cid] = record_data
    _IN_MEMORY_PUBLISHED.add(cid)

    if _redis_client is not None and _redis_status == "connected":
        try:
            _redis_client.set(f"oasf:record:{cid}", json.dumps(record_data, default=str))
            _redis_client.sadd("oasf:cids:all", cid)
            _redis_client.sadd("oasf:cids:published", cid)
        except Exception as exc:
            logger.debug("Failed saving OASF record to Redis: %s", exc)

    if _pg_session_factory is not None and _pg_status == "connected" and OasfRecordModel is not None:
        session = _pg_session_factory()
        try:
            name = record_data.get("name", "unnamed")
            version = record_data.get("version", "v1.0.0")
            created_at = record_data.get("created_at") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            existing = session.query(OasfRecordModel).filter_by(cid=cid).first()
            if existing:
                existing.name = name
                existing.version = version
                existing.record_json = json.dumps(record_data, default=str)
                existing.is_published = 1
            else:
                session.add(
                    OasfRecordModel(
                        cid=cid,
                        name=name,
                        version=version,
                        created_at=created_at,
                        record_json=json.dumps(record_data, default=str),
                        is_published=1,
                    )
                )
            session.commit()
        except Exception as exc:
            session.rollback()
            logger.warning("Failed saving OASF record to PostgreSQL: %s", exc)
        finally:
            session.close()


def get_oasf_record(cid: str) -> dict[str, Any] | None:
    """Retrieve an OASF record by CID from memory, Redis, or PostgreSQL."""
    if cid in _IN_MEMORY_RECORDS:
        return _IN_MEMORY_RECORDS[cid]

    if _redis_client is not None and _redis_status == "connected":
        try:
            raw = _redis_client.get(f"oasf:record:{cid}")
            if raw:
                data = json.loads(raw)
                _IN_MEMORY_RECORDS[cid] = data
                return data
        except Exception:
            pass

    if _pg_session_factory is not None and _pg_status == "connected" and OasfRecordModel is not None:
        session = _pg_session_factory()
        try:
            r = session.query(OasfRecordModel).filter_by(cid=cid).first()
            if r:
                data = json.loads(r.record_json)
                _IN_MEMORY_RECORDS[cid] = data
                return data
        except Exception:
            pass
        finally:
            session.close()

    return None


def get_all_oasf_records() -> dict[str, dict[str, Any]]:
    """Retrieve all stored OASF records."""
    records = dict(_IN_MEMORY_RECORDS)
    if _pg_session_factory is not None and _pg_status == "connected" and OasfRecordModel is not None:
        session = _pg_session_factory()
        try:
            rows = session.query(OasfRecordModel).all()
            for r in rows:
                if r.cid not in records:
                    try:
                        records[r.cid] = json.loads(r.record_json)
                    except Exception:
                        pass
        except Exception:
            pass
        finally:
            session.close()
    return records


def delete_oasf_record(cid: str) -> None:
    """Delete an OASF record by CID."""
    _IN_MEMORY_RECORDS.pop(cid, None)
    _IN_MEMORY_PUBLISHED.discard(cid)

    if _redis_client is not None and _redis_status == "connected":
        try:
            _redis_client.delete(f"oasf:record:{cid}")
            _redis_client.srem("oasf:cids:all", cid)
            _redis_client.srem("oasf:cids:published", cid)
        except Exception:
            pass

    if _pg_session_factory is not None and _pg_status == "connected" and OasfRecordModel is not None:
        session = _pg_session_factory()
        try:
            session.query(OasfRecordModel).filter_by(cid=cid).delete()
            session.commit()
        except Exception:
            session.rollback()
        finally:
            session.close()


def set_record_published(cid: str, published: bool = True) -> None:
    """Mark record routing publication state."""
    if published:
        _IN_MEMORY_PUBLISHED.add(cid)
    else:
        _IN_MEMORY_PUBLISHED.discard(cid)

    if _redis_client is not None and _redis_status == "connected":
        try:
            if published:
                _redis_client.sadd("oasf:cids:published", cid)
            else:
                _redis_client.srem("oasf:cids:published", cid)
        except Exception:
            pass

    if _pg_session_factory is not None and _pg_status == "connected" and OasfRecordModel is not None:
        session = _pg_session_factory()
        try:
            r = session.query(OasfRecordModel).filter_by(cid=cid).first()
            if r:
                r.is_published = 1 if published else 0
                session.commit()
        except Exception:
            session.rollback()
        finally:
            session.close()


def is_record_published(cid: str) -> bool:
    """Check if record is published in routing."""
    return cid in _IN_MEMORY_PUBLISHED


def save_oasf_referrer(cid: str, referrer: dict[str, Any]) -> None:
    """Save an OCI/OASF referrer attachment (SBOM, verification, etc.)."""
    if cid not in _IN_MEMORY_REFERRERS:
        _IN_MEMORY_REFERRERS[cid] = []
    _IN_MEMORY_REFERRERS[cid].append(referrer)


def get_oasf_referrers(cid: str, ref_type: str | None = None) -> list[dict[str, Any]]:
    """Retrieve referrers for a CID."""
    items = _IN_MEMORY_REFERRERS.get(cid, [])
    if ref_type:
        items = [i for i in items if i.get("type") == ref_type]
    return items


def delete_oasf_referrer(cid: str, ref_type: str | None = None) -> int:
    """Delete referrers for a CID."""
    if cid not in _IN_MEMORY_REFERRERS:
        return 0
    if not ref_type:
        cnt = len(_IN_MEMORY_REFERRERS[cid])
        _IN_MEMORY_REFERRERS.pop(cid, None)
        return cnt
    before = len(_IN_MEMORY_REFERRERS[cid])
    _IN_MEMORY_REFERRERS[cid] = [i for i in _IN_MEMORY_REFERRERS[cid] if i.get("type") != ref_type]
    return before - len(_IN_MEMORY_REFERRERS[cid])


# =========================================================================== #
# Publication Management
# =========================================================================== #

def save_publication(pub_id: str, cids: list[str]) -> dict[str, Any]:
    """Store publication metadata."""
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    record = {
        "publication_id": pub_id,
        "cids": cids,
        "status": "COMPLETED",
        "created_time": now,
        "last_update_time": now,
    }
    _IN_MEMORY_PUBLICATIONS[pub_id] = record
    for cid in cids:
        set_record_published(cid, True)
    return record


def get_publication(pub_id: str) -> dict[str, Any] | None:
    """Retrieve publication by publication_id."""
    return _IN_MEMORY_PUBLICATIONS.get(pub_id)


def list_publications(limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
    """List stored publications with pagination."""
    all_pubs = list(_IN_MEMORY_PUBLICATIONS.values())
    return all_pubs[offset : offset + limit]


# =========================================================================== #
# Federation Sync Management
# =========================================================================== #

def save_sync_job(sync_data: dict[str, Any]) -> dict[str, Any]:
    """Store federation sync job."""
    sync_id = sync_data.get("sync_id") or f"sync-{int(time.time()*1000)}"
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    job = {
        "sync_id": sync_id,
        "status": sync_data.get("status", "COMPLETED"),
        "remote_directory_url": sync_data.get("remote_directory_url", ""),
        "remote_registry_url": sync_data.get("remote_registry_url", ""),
        "repository_name": sync_data.get("repository_name", ""),
        "cids": sync_data.get("cids", []),
        "created_time": now,
        "last_update_time": now,
    }
    _IN_MEMORY_SYNCS[sync_id] = job
    return job


def get_sync_job(sync_id: str) -> dict[str, Any] | None:
    """Retrieve federation sync job by sync_id."""
    return _IN_MEMORY_SYNCS.get(sync_id)


def list_sync_jobs(limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
    """List federation sync jobs with pagination."""
    all_syncs = list(_IN_MEMORY_SYNCS.values())
    return all_syncs[offset : offset + limit]


def delete_sync_job(sync_id: str) -> bool:
    """Delete a federation sync job by sync_id."""
    if sync_id in _IN_MEMORY_SYNCS:
        del _IN_MEMORY_SYNCS[sync_id]
        return True
    return False


# =========================================================================== #
# Event Broadcasting
# =========================================================================== #

def record_directory_event(event_type: str, details: dict[str, Any]) -> None:
    """Append a directory event to the in-memory event stream."""
    evt = {
        "event_type": event_type,
        "timestamp": time.time(),
        "details": details,
    }
    _IN_MEMORY_EVENT_QUEUE.append(evt)
    # Keep queue bounded
    if len(_IN_MEMORY_EVENT_QUEUE) > 500:
        del _IN_MEMORY_EVENT_QUEUE[:100]


def get_recent_directory_events(since_timestamp: float = 0.0) -> list[dict[str, Any]]:
    """Get directory events recorded since timestamp."""
    return [e for e in _IN_MEMORY_EVENT_QUEUE if e["timestamp"] > since_timestamp]


# =========================================================================== #
# Microsoft Foundry Audit History Persistence
# =========================================================================== #

def record_foundry_audit_event(event: dict[str, Any]) -> dict[str, Any]:
    """Persist a Microsoft Foundry sync/change audit event across memory, Redis, and PostgreSQL."""
    entry = {
        "audit_id": event.get("audit_id") or f"audit-{uuid.uuid4().hex[:12]}",
        "timestamp": event.get("timestamp") or datetime.now(tz=timezone.utc).isoformat(),
        "action": str(event.get("action") or "SYNC_RUN"),
        "trigger": str(event.get("trigger") or "system"),
        "status": str(event.get("status") or "success"),
        "agent_id": event.get("agent_id"),
        "agent_name": event.get("agent_name"),
        "cid": event.get("cid"),
        "previous_cid": event.get("previous_cid"),
        "summary": str(event.get("summary") or ""),
        "changes": event.get("changes") or {},
        "details": event.get("details") or {},
    }

    # 1. In-memory (newest first, bounded to 1000)
    _IN_MEMORY_FOUNDRY_AUDIT.insert(0, entry)
    if len(_IN_MEMORY_FOUNDRY_AUDIT) > 1000:
        del _IN_MEMORY_FOUNDRY_AUDIT[1000:]

    # 2. Redis
    if _redis_client is not None and _redis_status == "connected":
        try:
            _redis_client.lpush("foundry:audit:log", json.dumps(entry, default=str))
            _redis_client.ltrim("foundry:audit:log", 0, 999)
        except Exception as exc:
            logger.warning("Failed to write Foundry audit event to Redis: %s", exc)

    # 3. PostgreSQL
    if _pg_session_factory is not None and _pg_status == "connected" and FoundryAuditLogModel is not None:
        session = _pg_session_factory()
        try:
            row = FoundryAuditLogModel(
                audit_id=entry["audit_id"],
                timestamp=entry["timestamp"],
                action=entry["action"],
                trigger=entry["trigger"],
                status=entry["status"],
                agent_id=entry["agent_id"],
                agent_name=entry["agent_name"],
                cid=entry["cid"],
                previous_cid=entry["previous_cid"],
                summary=entry["summary"],
                changes_json=json.dumps(entry["changes"], default=str),
                details_json=json.dumps(entry["details"], default=str),
            )
            session.add(row)
            session.commit()
        except Exception as exc:
            session.rollback()
            logger.warning("Failed to write Foundry audit event to PostgreSQL: %s", exc)
        finally:
            session.close()

    return entry


def list_foundry_audit_events(
    *,
    action: str | None = None,
    agent_id: str | None = None,
    trigger: str | None = None,
    status: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Retrieve Microsoft Foundry audit history (newest first) with optional filters."""
    items: list[dict[str, Any]] | None = None

    # 1. PostgreSQL preferred
    if _pg_session_factory is not None and _pg_status == "connected" and FoundryAuditLogModel is not None:
        session = _pg_session_factory()
        try:
            q = session.query(FoundryAuditLogModel)
            if action:
                q = q.filter(FoundryAuditLogModel.action == action)
            if agent_id:
                q = q.filter(FoundryAuditLogModel.agent_id == agent_id)
            if trigger:
                q = q.filter(FoundryAuditLogModel.trigger == trigger)
            if status:
                q = q.filter(FoundryAuditLogModel.status == status)
            rows = q.order_by(FoundryAuditLogModel.timestamp.desc()).limit(limit).all()
            items = [
                {
                    "audit_id": r.audit_id,
                    "timestamp": r.timestamp,
                    "action": r.action,
                    "trigger": r.trigger,
                    "status": r.status,
                    "agent_id": r.agent_id,
                    "agent_name": r.agent_name,
                    "cid": r.cid,
                    "previous_cid": r.previous_cid,
                    "summary": r.summary,
                    "changes": json.loads(r.changes_json or "{}"),
                    "details": json.loads(r.details_json or "{}"),
                }
                for r in rows
            ]
        except Exception as exc:
            logger.warning("Failed to query Foundry audit events from PostgreSQL: %s", exc)
        finally:
            session.close()

    # 2. Redis fallback
    if items is None and _redis_client is not None and _redis_status == "connected":
        try:
            raw_list = _redis_client.lrange("foundry:audit:log", 0, 999)
            parsed = [json.loads(x) for x in raw_list]
            items = parsed
        except Exception as exc:
            logger.warning("Failed to query Foundry audit events from Redis: %s", exc)

    # 3. In-memory fallback
    if items is None:
        items = list(_IN_MEMORY_FOUNDRY_AUDIT)

    # Apply filters when read from Redis/memory
    filtered = [
        e
        for e in items
        if (not action or e.get("action") == action)
        and (not agent_id or e.get("agent_id") == agent_id)
        and (not trigger or e.get("trigger") == trigger)
        and (not status or e.get("status") == status)
    ]
    return filtered[:limit]


def clear_foundry_audit_events() -> int:
    """Clear all Microsoft Foundry audit history across memory, Redis, and PostgreSQL."""
    count = len(_IN_MEMORY_FOUNDRY_AUDIT)
    _IN_MEMORY_FOUNDRY_AUDIT.clear()

    if _redis_client is not None and _redis_status == "connected":
        try:
            rlen = _redis_client.llen("foundry:audit:log")
            count = max(count, int(rlen or 0))
            _redis_client.delete("foundry:audit:log")
        except Exception as exc:
            logger.warning("Failed to clear Foundry audit events in Redis: %s", exc)

    if _pg_session_factory is not None and _pg_status == "connected" and FoundryAuditLogModel is not None:
        session = _pg_session_factory()
        try:
            deleted = session.query(FoundryAuditLogModel).delete()
            session.commit()
            count = max(count, int(deleted or 0))
        except Exception as exc:
            session.rollback()
            logger.warning("Failed to clear Foundry audit events in PostgreSQL: %s", exc)
        finally:
            session.close()

    return count


# =========================================================================== #
# AgentGym Enterprise Evaluation & Optimization Runs
# =========================================================================== #


def _normalize_agentgym_run(run_data: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any]:
    """Normalize an AgentGym run payload with top-level summary fields and timestamps."""
    now = datetime.now(timezone.utc).isoformat()
    merged = dict(existing or {})
    merged.update(run_data)

    run_id = str(merged.get("run_id") or uuid.uuid4().hex)
    summary = merged.get("summary") if isinstance(merged.get("summary"), dict) else {}

    passed_tasks = int(
        (summary["passed_tasks"] if "passed_tasks" in summary else merged.get("passed_tasks", 0)) or 0
    )
    total_tasks = int(
        (summary["total_tasks"] if "total_tasks" in summary else merged.get("total_tasks", 0)) or 0
    )
    meets_threshold = bool(
        summary["meets_threshold"] if "meets_threshold" in summary else merged.get("meets_threshold", False)
    )

    merged["run_id"] = run_id
    merged["pack_id"] = str(merged.get("pack_id") or "")
    merged["agent_id"] = merged.get("agent_id")
    merged["agent_name"] = str(merged.get("agent_name") or "")
    merged["mode"] = str(merged.get("mode") or "evaluate")
    merged["status"] = str(merged.get("status") or "queued")
    merged["passed_tasks"] = passed_tasks
    merged["total_tasks"] = total_tasks
    merged["meets_threshold"] = meets_threshold
    merged["accepted"] = bool(merged.get("accepted", False))
    merged["selected_prompt"] = str(merged.get("selected_prompt") or "")
    merged["created_at"] = str(merged.get("created_at") or (existing or {}).get("created_at") or now)
    merged["updated_at"] = now
    return merged


def _matches_agentgym_filters(
    item: dict[str, Any],
    *,
    agent_id: str | None = None,
    agent_name: str | None = None,
    pack_id: str | None = None,
) -> bool:
    """Return True when a stored AgentGym run matches optional filter parameters."""
    if agent_id and item.get("agent_id") != agent_id:
        return False
    if agent_name and item.get("agent_name") != agent_name:
        return False
    if pack_id and item.get("pack_id") != pack_id:
        return False
    return True


def save_agentgym_run(run_data: dict[str, Any]) -> dict[str, Any]:
    """Persist or update an AgentGym evaluation/optimization run across PG, Redis, and memory."""
    run_id = str(run_data.get("run_id") or "")
    existing = _IN_MEMORY_AGENTGYM_RUNS.get(run_id) if run_id else None
    record = _normalize_agentgym_run(run_data, existing=existing)
    run_id = record["run_id"]

    _IN_MEMORY_AGENTGYM_RUNS[run_id] = record
    serialized = json.dumps(record, default=str)

    if _pg_session_factory is not None and _pg_status == "connected" and AgentGymRunModel is not None:
        session = _pg_session_factory()
        try:
            row = session.query(AgentGymRunModel).filter_by(run_id=run_id).first()
            if row is None:
                row = AgentGymRunModel(run_id=run_id, created_at=record["created_at"])
                session.add(row)
            row.pack_id = record["pack_id"]
            row.agent_id = record["agent_id"]
            row.agent_name = record["agent_name"]
            row.mode = record["mode"]
            row.status = record["status"]
            row.passed_tasks = record["passed_tasks"]
            row.total_tasks = record["total_tasks"]
            row.meets_threshold = record["meets_threshold"]
            row.accepted = record["accepted"]
            row.selected_prompt = record["selected_prompt"]
            row.updated_at = record["updated_at"]
            row.payload_json = serialized
            session.commit()
        except Exception as exc:
            session.rollback()
            logger.warning("Failed to save AgentGym run to PostgreSQL: %s", exc)
        finally:
            session.close()

    if _redis_client is not None and _redis_status == "connected":
        try:
            _redis_client.set(f"agentgym:run:{run_id}", serialized)
            _redis_client.lrem("agentgym:runs:ids", 0, run_id)
            _redis_client.lpush("agentgym:runs:ids", run_id)
            _redis_client.ltrim("agentgym:runs:ids", 0, 999)
        except Exception as exc:
            logger.warning("Failed to cache AgentGym run in Redis: %s", exc)

    return dict(record)


def get_agentgym_run(run_id: str) -> dict[str, Any] | None:
    """Retrieve a single AgentGym run by ID from PostgreSQL, Redis, or in-memory cache."""
    if _pg_session_factory is not None and _pg_status == "connected" and AgentGymRunModel is not None:
        session = _pg_session_factory()
        try:
            row = session.query(AgentGymRunModel).filter_by(run_id=run_id).first()
            if row is not None and row.payload_json:
                return json.loads(row.payload_json)
        except Exception as exc:
            logger.warning("Failed to read AgentGym run from PostgreSQL: %s", exc)
        finally:
            session.close()

    if _redis_client is not None and _redis_status == "connected":
        try:
            raw = _redis_client.get(f"agentgym:run:{run_id}")
            if raw:
                return json.loads(raw)
        except Exception as exc:
            logger.warning("Failed to read AgentGym run from Redis: %s", exc)

    cached = _IN_MEMORY_AGENTGYM_RUNS.get(run_id)
    return dict(cached) if cached is not None else None


def list_agentgym_runs(
    *,
    agent_id: str | None = None,
    agent_name: str | None = None,
    pack_id: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """List persisted AgentGym runs (newest first) with optional agent or pack filters."""
    items: list[dict[str, Any]] | None = None

    if _pg_session_factory is not None and _pg_status == "connected" and AgentGymRunModel is not None:
        session = _pg_session_factory()
        try:
            q = session.query(AgentGymRunModel)
            if agent_id:
                q = q.filter(AgentGymRunModel.agent_id == agent_id)
            if agent_name:
                q = q.filter(AgentGymRunModel.agent_name == agent_name)
            if pack_id:
                q = q.filter(AgentGymRunModel.pack_id == pack_id)
            rows = q.order_by(AgentGymRunModel.updated_at.desc()).limit(limit).all()
            items = [json.loads(r.payload_json or "{}") for r in rows]
        except Exception as exc:
            logger.warning("Failed to list AgentGym runs from PostgreSQL: %s", exc)
        finally:
            session.close()

    if items is None and _redis_client is not None and _redis_status == "connected":
        try:
            run_ids = _redis_client.lrange("agentgym:runs:ids", 0, 999)
            if run_ids:
                raw_values = _redis_client.mget([f"agentgym:run:{rid}" for rid in run_ids])
                items = [json.loads(raw) for raw in raw_values if raw]
            else:
                items = []
        except Exception as exc:
            logger.warning("Failed to list AgentGym runs from Redis: %s", exc)

    if items is None:
        items = sorted(
            (dict(v) for v in _IN_MEMORY_AGENTGYM_RUNS.values()),
            key=lambda item: str(item.get("updated_at") or item.get("created_at") or ""),
            reverse=True,
        )

    filtered = [
        item
        for item in items
        if _matches_agentgym_filters(item, agent_id=agent_id, agent_name=agent_name, pack_id=pack_id)
    ]
    return filtered[:limit]


def clear_agentgym_runs() -> int:
    """Clear all AgentGym run records across memory, Redis, and PostgreSQL."""
    count = len(_IN_MEMORY_AGENTGYM_RUNS)
    _IN_MEMORY_AGENTGYM_RUNS.clear()

    if _redis_client is not None and _redis_status == "connected":
        try:
            run_ids = _redis_client.lrange("agentgym:runs:ids", 0, 999)
            keys = [f"agentgym:run:{rid}" for rid in run_ids] + ["agentgym:runs:ids"]
            if keys:
                _redis_client.delete(*keys)
            count = max(count, len(run_ids))
        except Exception as exc:
            logger.warning("Failed to clear AgentGym runs from Redis: %s", exc)

    if _pg_session_factory is not None and _pg_status == "connected" and AgentGymRunModel is not None:
        session = _pg_session_factory()
        try:
            deleted = session.query(AgentGymRunModel).delete()
            session.commit()
            count = max(count, int(deleted or 0))
        except Exception as exc:
            session.rollback()
            logger.warning("Failed to clear AgentGym runs from PostgreSQL: %s", exc)
        finally:
            session.close()

    return count




