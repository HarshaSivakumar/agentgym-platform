# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
APScheduler-based background auto-sync for Microsoft Azure AI Foundry agents.

The scheduler is started during FastAPI lifespan (startup) and stopped on shutdown.
The sync interval is configurable via FOUNDRY_SYNC_INTERVAL_SECONDS (default 30s)
or FOUNDRY_SYNC_INTERVAL_MINUTES.
Auto-sync runs automatically when FOUNDRY_AUTO_SYNC_ENABLED=true (default).
"""

from __future__ import annotations

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

logger = logging.getLogger(__name__)

# Module-level scheduler instance and metadata shared across the app
_scheduler: AsyncIOScheduler | None = None
_configured_interval_seconds: int | None = None


def get_scheduler() -> AsyncIOScheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = AsyncIOScheduler(timezone="UTC")
    return _scheduler


async def _run_foundry_sync(app_state) -> None:
    """
    Async wrapper called by APScheduler.
    Runs the sync in a thread pool to avoid blocking the event loop.
    """
    import asyncio
    from app.foundry_sync import sync_foundry_agents

    dir_client = getattr(app_state, "dir_client", None)
    azure_credential = getattr(app_state, "azure_credential", None)
    project_endpoint = getattr(app_state, "foundry_project_endpoint", None)
    publish = getattr(app_state, "foundry_publish_to_routing", True)

    if not dir_client or not azure_credential or not project_endpoint:
        logger.warning(
            "Auto-sync skipped: Directory client, Azure credential, or project "
            "endpoint not configured."
        )
        return

    logger.info("Auto-sync: starting Azure AI Foundry sync…")
    summary = await asyncio.to_thread(
        sync_foundry_agents,
        dir_client,
        project_endpoint,
        azure_credential,
        publish_to_routing=publish,
        trigger="auto_sync",
    )
    logger.info(
        "Auto-sync complete: fetched=%d created=%d updated=%d deleted=%d skipped=%d errors=%d",
        summary["total_fetched"],
        summary.get("created", 0),
        summary.get("updated", 0),
        summary.get("deleted", 0),
        summary["skipped_unchanged"],
        len(summary["errors"]),
    )
    if summary["errors"]:
        for err in summary["errors"]:
            logger.warning("Auto-sync error: %s", err)


def start_auto_sync(
    app_state,
    interval_minutes: int | None = None,
    interval_seconds: int | None = None,
    run_immediately: bool = True,
) -> None:
    """Start (or reconfigure) the APScheduler auto-sync job.

    If run_immediately is True, the first sync fires immediately on startup
    and then repeats at the configured interval.
    """
    global _configured_interval_seconds
    from datetime import datetime, timezone

    if interval_seconds is not None:
        effective_seconds = max(5, int(interval_seconds))
    elif interval_minutes is not None:
        effective_seconds = max(5, int(interval_minutes) * 60)
    else:
        effective_seconds = 30

    _configured_interval_seconds = effective_seconds
    scheduler = get_scheduler()

    # Remove any existing foundry-sync job before adding
    if scheduler.get_job("foundry_auto_sync"):
        scheduler.remove_job("foundry_auto_sync")

    scheduler.add_job(
        _run_foundry_sync,
        trigger=IntervalTrigger(seconds=effective_seconds),
        id="foundry_auto_sync",
        name="Azure AI Foundry direct auto-sync",
        args=[app_state],
        replace_existing=True,
        misfire_grace_time=60,
        next_run_time=datetime.now(timezone.utc) if run_immediately else None,
    )

    if not scheduler.running:
        scheduler.start()

    from app.storage import record_foundry_audit_event
    record_foundry_audit_event(
        {
            "action": "SCHEDULER_STARTED",
            "trigger": "scheduler",
            "status": "success",
            "summary": f"Auto-sync scheduler started (interval={effective_seconds}s)",
            "details": {"interval_seconds": effective_seconds},
        }
    )

    logger.info(
        "Azure AI Foundry auto-sync scheduled every %d seconds.", effective_seconds
    )


def stop_auto_sync() -> None:
    """Stop the scheduler gracefully and reset it so it can be restarted later."""
    global _scheduler, _configured_interval_seconds
    was_running = False
    if _scheduler is not None:
        if _scheduler.running:
            _scheduler.shutdown(wait=False)
            was_running = True
            logger.info("Auto-sync scheduler stopped.")
        _scheduler = None
    _configured_interval_seconds = None
    if was_running:
        from app.storage import record_foundry_audit_event
        record_foundry_audit_event(
            {
                "action": "SCHEDULER_STOPPED",
                "trigger": "scheduler",
                "status": "success",
                "summary": "Auto-sync scheduler stopped",
            }
        )


def pause_auto_sync() -> None:
    scheduler = get_scheduler()
    if scheduler.running:
        scheduler.pause_job("foundry_auto_sync")
        from app.storage import record_foundry_audit_event
        record_foundry_audit_event(
            {
                "action": "SCHEDULER_PAUSED",
                "trigger": "scheduler",
                "status": "success",
                "summary": "Auto-sync scheduler paused",
            }
        )
        logger.info("Auto-sync paused.")


def resume_auto_sync() -> None:
    scheduler = get_scheduler()
    if scheduler.running:
        scheduler.resume_job("foundry_auto_sync")
        from app.storage import record_foundry_audit_event
        record_foundry_audit_event(
            {
                "action": "SCHEDULER_RESUMED",
                "trigger": "scheduler",
                "status": "success",
                "summary": "Auto-sync scheduler resumed",
            }
        )
        logger.info("Auto-sync resumed.")


def get_auto_sync_status() -> dict:
    """Return the current auto-sync job status."""
    from app.foundry_sync import get_last_sync_at

    scheduler = _scheduler
    job = scheduler.get_job("foundry_auto_sync") if scheduler else None
    last_sync = get_last_sync_at()
    if job is None:
        return {
            "enabled": False,
            "status": "not_configured",
            "interval_seconds": _configured_interval_seconds,
            "last_sync_at": last_sync,
        }
    return {
        "enabled": True,
        "status": "running" if job.next_run_time is not None else "paused",
        "next_run": job.next_run_time.isoformat() if job.next_run_time else None,
        "job_id": job.id,
        "job_name": job.name,
        "interval_seconds": _configured_interval_seconds,
        "last_sync_at": last_sync,
    }
