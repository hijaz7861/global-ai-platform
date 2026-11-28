"""Durable database-coordinated scheduler for bounded platform maintenance.

The last committed platform.maintenance_completed audit event is the
persistent schedule checkpoint. PostgreSQL advisory locking is held on the
same connection used by the maintenance runner. SQLite is local-only.
"""
from __future__ import annotations

import argparse
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import time
from threading import Lock
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings, validate_runtime_settings
from app.db import SessionLocal, engine
from app.maintenance import run_maintenance_once
from app.models import AuditEvent

_LOCK_NAME = "hijaz-one:platform-maintenance:v1"
_LOCAL_LOCK = Lock()


def _as_utc(value: datetime) -> datetime:
    """Normalize SQLite's naive DateTime values and aware timestamps to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


@contextmanager
def _scheduler_session_factory(
    session_factory: Callable[[], Session],
    database_engine: Engine,
    *,
    lock_name: str = _LOCK_NAME,
) -> Iterator[tuple[Callable[[], Session], bool]]:
    """Hold one scheduler lock and, on PostgreSQL, bind all work to its connection."""
    if not lock_name or len(lock_name) > 128:
        raise ValueError("Invalid scheduler lock name")

    if database_engine.dialect.name == "postgresql":
        connection = database_engine.connect()
        acquired = False
        try:
            acquired = bool(
                connection.execute(
                    text(
                        "SELECT pg_try_advisory_lock("
                        "hashtextextended(:lock_name, 0))"
                    ),
                    {"lock_name": lock_name},
                ).scalar_one()
            )
            # Session-level advisory locks survive transaction commits. Every
            # maintenance Session is bound to this same connection, so a
            # disconnect aborts the work and releases the lock together.
            connection.commit()
            bound_factory = sessionmaker(
                bind=connection,
                autoflush=False,
                autocommit=False,
                expire_on_commit=False,
            )
            yield bound_factory if acquired else session_factory, acquired
        finally:
            if acquired:
                try:
                    released = bool(
                        connection.execute(
                            text(
                                "SELECT pg_advisory_unlock("
                                "hashtextextended(:lock_name, 0))"
                            ),
                            {"lock_name": lock_name},
                        ).scalar_one()
                    )
                    connection.commit()
                    if not released:
                        raise RuntimeError("Maintenance scheduler lock was lost")
                except Exception:
                    # Never return a connection with an unknown advisory-lock state to the pool.
                    connection.invalidate()
                    raise
            connection.close()
        return

    if database_engine.dialect.name == "sqlite":
        # SQLite has no cross-process advisory lock. This is intentionally
        # limited to a single local scheduler process.
        acquired = _LOCAL_LOCK.acquire(blocking=False)
        try:
            yield session_factory, acquired
        finally:
            if acquired:
                _LOCAL_LOCK.release()
        return

    raise RuntimeError("Maintenance scheduler supports PostgreSQL or local SQLite only")


def run_scheduler_once(
    session_factory: Callable[[], Session] = SessionLocal,
    *,
    database_engine: Engine = engine,
    interval_seconds: int = 3600,
    order_limit: int = 100,
    role_entitlement_limit: int = 100,
    now: datetime | None = None,
    lock_name: str = _LOCK_NAME,
) -> dict[str, Any]:
    """Run one due maintenance batch, or return a non-error skip status.

    A committed audit event is the durable last-success checkpoint. Missed
    intervals coalesce into one bounded run rather than a catch-up burst.
    """
    if not 60 <= interval_seconds <= 86_400:
        raise ValueError("interval_seconds must be between 60 and 86400")
    if not 1 <= order_limit <= 500:
        raise ValueError("order_limit must be between 1 and 500")
    if not 1 <= role_entitlement_limit <= 500:
        raise ValueError("role_entitlement_limit must be between 1 and 500")

    current = _as_utc(now or datetime.now(timezone.utc))
    with _scheduler_session_factory(
        session_factory,
        database_engine,
        lock_name=lock_name,
    ) as (active_factory, acquired):
        if not acquired:
            return {"status": "locked"}

        with active_factory() as db:
            last_completed_at = db.scalar(
                select(AuditEvent.created_at)
                .where(AuditEvent.action == "platform.maintenance_completed")
                .order_by(AuditEvent.created_at.desc())
                .limit(1)
            )

        if last_completed_at is not None:
            next_run_at = _as_utc(last_completed_at) + timedelta(
                seconds=interval_seconds
            )
            if current < next_run_at:
                return {
                    "status": "not_due",
                    "next_run_at": next_run_at.isoformat(),
                }

        result = run_maintenance_once(
            active_factory,
            order_limit=order_limit,
            role_entitlement_limit=role_entitlement_limit,
            now=current,
        )
        # Do not emit order IDs or memory content to scheduler logs.
        return {
            "status": "completed",
            "expired_orders": int(result["expired_orders"]),
            "expired_role_entitlements": int(result["expired_role_entitlements"]),
            "security_cleanup": {
                key: int(value)
                for key, value in result["security_cleanup"].items()
                if isinstance(value, int)
            },
            "expired_memory_records_deleted": int(
                result["expired_memory_records_deleted"]
            ),
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="HIJAZ ONE durable maintenance scheduler"
    )
    parser.add_argument("--once", action="store_true", help="Check and run at most once")
    parser.add_argument(
        "--poll-seconds",
        type=float,
        default=settings.maintenance_poll_seconds,
    )
    parser.add_argument(
        "--interval-seconds",
        type=int,
        default=settings.maintenance_interval_seconds,
    )
    parser.add_argument(
        "--order-limit",
        type=int,
        default=settings.maintenance_order_limit,
    )
    parser.add_argument("--role-entitlement-limit", type=int, default=settings.maintenance_role_entitlement_limit)
    args = parser.parse_args(argv)
    if not 1 <= args.poll_seconds <= 300:
        parser.error("--poll-seconds must be between 1 and 300")
    if not 60 <= args.interval_seconds <= 86_400:
        parser.error("--interval-seconds must be between 60 and 86400")
    if not 1 <= args.order_limit <= 500:
        parser.error("--order-limit must be between 1 and 500")
    if not 1 <= args.role_entitlement_limit <= 500:
        parser.error("--role-entitlement-limit must be between 1 and 500")

    validate_runtime_settings(settings)
    while True:
        try:
            result = run_scheduler_once(
                interval_seconds=args.interval_seconds,
                order_limit=args.order_limit,
                role_entitlement_limit=args.role_entitlement_limit,
            )
            if args.once or result["status"] == "completed":
                print(json.dumps(result, sort_keys=True), flush=True)
        except Exception:
            # Database/provider exception text can contain connection details.
            print(
                json.dumps(
                    {
                        "status": "error",
                        "error_code": "maintenance_scheduler_iteration_failed",
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
            if args.once:
                return 1
        if args.once:
            return 0
        time.sleep(args.poll_seconds)


if __name__ == "__main__":
    raise SystemExit(main())
