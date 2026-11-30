"""Agent run tracking: every agent execution becomes an agent_runs row with its tool trace."""
from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from ..models import AgentRun


def _short(v: Any, n: int = 300) -> Any:
    if isinstance(v, (int, float, bool)) or v is None:
        return v
    s = str(v)
    return s if len(s) <= n else s[:n] + "…"


class RunTracker:
    """Use as `with RunTracker(db, family_id, workflow, workflow_run, agent) as t:`."""

    def __init__(self, db: Session, family_id: int | None, workflow: str, workflow_run: str, agent: str,
                 input_summary: str = ""):
        self.db = db
        self.model: str | None = None
        self.tokens_in = 0
        self.tokens_out = 0
        self.trace: list[dict] = []
        self.output_summary = ""
        self.skipped = False
        self.llm_calls = 0  # checked against AGENT_MAX_ITERATIONS in llm.complete_json
        self.run = AgentRun(family_id=family_id, workflow=workflow, workflow_run=workflow_run, agent=agent,
                            status="running", input_summary=input_summary, tool_trace=[])
        self._t0 = 0.0

    def tool(self, name: str, args: dict | None = None, result: Any = None) -> None:
        self.trace.append({"tool": name, "args": {k: _short(v) for k, v in (args or {}).items()},
                           "result": _short(result), "at": datetime.now(timezone.utc).isoformat()})

    def skip(self, reason: str) -> None:
        self.skipped = True
        self.output_summary = reason

    def __enter__(self) -> "RunTracker":
        self._t0 = time.perf_counter()
        self.db.add(self.run)
        self.db.flush()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        r = self.run
        r.model = self.model
        r.tokens_in, r.tokens_out = self.tokens_in, self.tokens_out
        r.tool_trace = self.trace
        r.latency_ms = int((time.perf_counter() - self._t0) * 1000)
        r.finished_at = datetime.now(timezone.utc)
        r.output_summary = self.output_summary
        if exc is not None:
            r.status = "failed"
            r.error = f"{exc_type.__name__}: {exc}"[:2000]
        else:
            r.status = "skipped" if self.skipped else "succeeded"
        self.db.flush()
        return False  # never swallow


def new_workflow_run() -> str:
    return uuid.uuid4().hex[:12]
