"""JSON-backed run records for browser-visible agent history."""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from .telemetry import RECORD_DIR, TRACE_FILE

_LOCK = threading.RLock()
RUN_DIR = RECORD_DIR / "runs"


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _run_path(run_id: str) -> Path:
    return RUN_DIR / f"{run_id}.json"


def create_run(kind: str, model: str, request: dict[str, Any]) -> dict[str, Any]:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    run_id = f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%S')}-{uuid4().hex[:8]}"
    record = {
        "id": run_id,
        "kind": kind,
        "model": model,
        "status": "queued",
        "created_at": _now(),
        "started_at": None,
        "finished_at": None,
        "request": request,
        "trace_id": None,
        "events": [],
        "result": None,
        "error": None,
    }
    save_run(record)
    return record


def save_run(record: dict[str, Any]) -> None:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    with _LOCK, _run_path(record["id"]).open("w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2, sort_keys=True)


def get_run(run_id: str) -> dict[str, Any] | None:
    path = _run_path(run_id)
    if not path.exists():
        return None
    with _LOCK, path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def update_run(run_id: str, **fields: Any) -> dict[str, Any] | None:
    record = get_run(run_id)
    if record is None:
        return None
    record.update(fields)
    save_run(record)
    return record


def append_event(run_id: str, event_type: str, payload: dict[str, Any]) -> None:
    record = get_run(run_id)
    if record is None:
        return
    record.setdefault("events", []).append(
        {"time": _now(), "type": event_type, "payload": payload}
    )
    save_run(record)


def finish_run(
    run_id: str,
    status: str,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    update_run(
        run_id,
        status=status,
        finished_at=_now(),
        result=result,
        error=error,
    )


def list_runs(limit: int = 25) -> list[dict[str, Any]]:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    for path in sorted(RUN_DIR.glob("*.json"), reverse=True):
        with _LOCK, path.open("r", encoding="utf-8") as fh:
            record = json.load(fh)
        records.append(
            {
                "id": record["id"],
                "kind": record["kind"],
                "model": record["model"],
                "status": record["status"],
                "created_at": record["created_at"],
                "started_at": record.get("started_at"),
                "finished_at": record.get("finished_at"),
                "trace_id": record.get("trace_id"),
                "summary": _summary(record),
            }
        )
        if len(records) >= limit:
            break
    return records


def get_trace(trace_id: str | None) -> list[dict[str, Any]]:
    if not trace_id or not TRACE_FILE.exists():
        return []
    spans = []
    with _LOCK, TRACE_FILE.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            span = json.loads(line)
            if span.get("trace_id") == trace_id:
                spans.append(span)
    return sorted(spans, key=lambda span: span.get("start_time") or "")


def _summary(record: dict[str, Any]) -> str:
    if record.get("error"):
        return record["error"]
    result = record.get("result") or {}
    if "assessment" in result:
        return result["assessment"]
    if "report" in result:
        return result["report"][:180]
    request = record.get("request") or {}
    return request.get("goal") or request.get("task") or ""

