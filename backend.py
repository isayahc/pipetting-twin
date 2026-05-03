"""FastAPI backend — bridges the AG2 agent to the WASM browser UI.

Architecture:
  POST /run-agent       → starts a lab experiment agent run in a background task
  GET  /status          → returns current plate state + experiment log
  POST /transfer        → manually trigger a well transfer (human override)
  POST /reset           → reset plate state
  WS   /ws              → WebSocket; browser connects here to receive live commands

When the agent calls prepare_plate / transfer, the backend pushes
JSON messages to all connected WebSocket clients so the browser
animates the action in real time.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

import uvicorn
from autogen.beta import tool
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from lab_feedback.instruments import LiquidHandler, PlateReader
from lab_feedback.researched_protocol import ResearchedProtocolPlan, normalize_deck
from lab_feedback.run_records import append_event, create_run, finish_run, get_run, get_trace, list_runs, update_run
from lab_feedback.telemetry import agent_telemetry, run_span

load_dotenv()

# ---------------------------------------------------------------------------
# Shared instrument state
# ---------------------------------------------------------------------------

plate_reader = PlateReader(noise_level=0.02, seed=42)
liquid_handler = LiquidHandler()

# 12-well visual plate mirroring the WASM UI layout (2 rows × 6 cols)
SAMPLE_NAMES = [
    "Buffer", "Enzyme", "Substrate", "Control",
    "Sample A", "Sample B", "Buffer", "Enzyme",
    "Substrate", "Control", "Sample A", "Sample B",
]
WELL_COLORS = [
    "#4e9af1", "#e04e4e", "#e0a84e", "#4ec97a",
    "#a34ef1", "#e04eb0", "#4e9af1", "#e04e4e",
    "#e0a84e", "#4ec97a", "#a34ef1", "#e04eb0",
]

# Track live volumes so /status can report them
_well_volumes: list[float] = [200.0] * 12
_well_samples: list[str] = list(SAMPLE_NAMES)
_well_colors: list[str] = list(WELL_COLORS)
_well_concentrations: list[float] = [0.0] * 12
_well_roles: list[str] = ["source", "source", "source", "control", "destination", "destination"] * 2


def _well_id(index: int) -> str:
    row = chr(65 + index // 6)
    col = (index % 6) + 1
    return f"{row}{col}"


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


async def _reply_body(reply: Any) -> str:
    body = getattr(reply, "body", "")
    if callable(body):
        value = body()
        if hasattr(value, "__await__"):
            return await value
        return value
    return body


# ---------------------------------------------------------------------------
# WebSocket connection manager
# ---------------------------------------------------------------------------

class ConnectionManager:
    def __init__(self) -> None:
        self._connections: list[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.append(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._connections.discard if False else None
        if ws in self._connections:
            self._connections.remove(ws)

    async def broadcast(self, payload: dict) -> None:
        dead = []
        for ws in self._connections:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._connections.remove(ws)


manager = ConnectionManager()


# ---------------------------------------------------------------------------
# Agent-callable tools (these push WS commands to the browser)
# ---------------------------------------------------------------------------

@tool
async def visual_transfer(source_index: int, target_index: int, volume_ul: float) -> dict:
    """Transfer liquid between two wells of the visual plate and animate it.

    Args:
        source_index: 0-based index of the source well (0 = A1 … 11 = B6).
        target_index: 0-based index of the target well.
        volume_ul: Volume to transfer in microlitres (max 260).

    Returns:
        Updated volumes for source and target wells.
    """
    global _well_volumes
    vol = min(volume_ul, _well_volumes[source_index], 260.0)
    _well_volumes[source_index] = round(_well_volumes[source_index] - vol, 2)
    _well_volumes[target_index] = round(min(260.0, _well_volumes[target_index] + vol), 2)

    await manager.broadcast({
        "type": "transfer",
        "source": source_index,
        "target": target_index,
        "volume_ul": vol,
    })
    # Brief pause so animation can start before the next tool call
    await asyncio.sleep(3.0)

    return {
        "source": _well_id(source_index),
        "target": _well_id(target_index),
        "transferred_ul": vol,
        "source_volume_ul": _well_volumes[source_index],
        "target_volume_ul": _well_volumes[target_index],
    }


@tool
async def get_visual_plate_state() -> dict:
    """Return the current volumes and sample info for all 12 wells."""
    return {
        "wells": [
            {
                "index": i,
                "id": _well_id(i),
                "sample": SAMPLE_NAMES[i],
                "volume_ul": _well_volumes[i],
            }
            for i in range(12)
        ]
    }


@tool
async def prepare_enzyme_assay(
    start_conc: float,
    end_conc: float,
    n_points: int = 8,
    log_scale: bool = True,
) -> dict:
    """Prepare a substrate dilution series using the liquid handler and animate it.

    Distributes source well (A1) liquid across wells A2-B6 to represent
    the dilution series, then broadcasts a sequence of transfer animations.

    Args:
        start_conc: Lowest substrate concentration in mM.
        end_conc: Highest substrate concentration in mM.
        n_points: Number of dilution steps (max 11 for the 12-well plate).
        log_scale: Use log spacing (recommended).

    Returns:
        plate_id and concentrations prepared.
    """
    result = liquid_handler.prepare_plate(start_conc, end_conc, n_points, log_scale)
    concs = result["concentrations_mM"]

    # Animate: source (index 0 = A1) distributes into wells 1..n
    for i, _ in enumerate(concs[:min(len(concs), 11)]):
        target_idx = i + 1
        if target_idx >= 12:
            break
        vol = 40.0
        _well_volumes[0] = max(0.0, _well_volumes[0] - vol)
        _well_volumes[target_idx] = min(260.0, _well_volumes[target_idx] + vol)
        await manager.broadcast({
            "type": "transfer",
            "source": 0,
            "target": target_idx,
            "volume_ul": vol,
        })
        await asyncio.sleep(2.5)

    return result


@tool
async def read_enzyme_plate(wavelength_nm: int = 450) -> dict:
    """Read absorbance from the current plate and broadcast a 'read' event to the UI.

    Args:
        wavelength_nm: Measurement wavelength (default 450 nm).

    Returns:
        Per-well absorbance readings.
    """
    concs = liquid_handler._current_concentrations
    if not concs:
        return {"error": "No plate prepared. Call prepare_enzyme_assay first."}
    readings = plate_reader.read(concs, wavelength_nm)
    await manager.broadcast({"type": "plate_read", "readings": readings})
    return readings


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield  # nothing to teardown


app = FastAPI(title="Lab Automation Agent Backend", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- WebSocket endpoint ----------

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            # Keep the connection alive; browser can send pings
            data = await ws.receive_text()
            if data == "ping":
                await ws.send_text("pong")
    except WebSocketDisconnect:
        manager.disconnect(ws)


# ---------- REST endpoints ----------

class RunAgentRequest(BaseModel):
    model: str = "gpt-4o-mini"
    max_cycles: int = 4
    task: str = (
        "Run a full enzyme kinetics experiment: prepare dilution series, "
        "read the plate, and estimate Km. Use the visual tools to animate "
        "every transfer on the UI."
    )
    api_key: str | None = None


class RunProtocolRequest(BaseModel):
    goal: str = "Prepare a 6-point serial dilution from A1 into A2-A6, then mix enzyme from B1 into each dilution well."
    model: str = "gpt-4o-mini"
    api_key: str | None = None


class RunResearchedProtocolRequest(BaseModel):
    goal: str = "Generate an enzyme kinetics assay protocol for a colorimetric plate reader and animate the core liquid handling steps."
    model: str = "gpt-4o-mini"
    api_key: str | None = None


def _plate_desc() -> str:
    return "\n".join(
        f"  {_well_id(i)} (index {i}): {_well_samples[i]}, "
        f"{_well_volumes[i]:.1f} uL, {_well_concentrations[i]:.3f} mg/mL, "
        f"role {_well_roles[i]}, color {_well_colors[i]}"
        for i in range(12)
    )


def _plate_state() -> list[dict[str, Any]]:
    return [
        {
            "index": i,
            "id": _well_id(i),
            "sample": _well_samples[i],
            "color": _well_colors[i],
            "volume_ul": _well_volumes[i],
            "concentration_mg_ml": _well_concentrations[i],
            "role": _well_roles[i],
        }
        for i in range(12)
    ]


def _apply_researched_deck(plan: ResearchedProtocolPlan) -> list[dict[str, Any]]:
    global _well_samples, _well_colors, _well_volumes, _well_concentrations, _well_roles
    deck = normalize_deck(plan.deck)
    _well_samples = [well.sample for well in deck]
    _well_colors = [well.color_hex for well in deck]
    _well_volumes = [round(well.volume_ul, 2) for well in deck]
    _well_concentrations = [round(well.concentration_mg_ml, 6) for well in deck]
    _well_roles = [well.role for well in deck]
    return _plate_state()


async def _broadcast_run_update(run_id: str) -> None:
    run = get_run(run_id)
    if run is None:
        return
    await manager.broadcast({"type": "run_updated", "run": run})


@app.post("/run-protocol")
async def run_protocol(req: RunProtocolRequest):
    """Run the two-agent pipeline: protocol generation + outcome prediction, then animate."""
    record = create_run(
        "protocol",
        req.model,
        req.model_dump(exclude={"api_key"}),
    )
    asyncio.create_task(_run_protocol_task(req, record["id"]))
    return {"status": "started", "run_id": record["id"], "goal": req.goal}


async def _run_protocol_task(req: RunProtocolRequest, run_id: str) -> None:
    from lab_feedback.agents import build_pipeline

    with run_span(run_id, "protocol", req.model) as trace_id:
        update_run(run_id, status="running", started_at=_now_iso(), trace_id=trace_id)
        await _broadcast_run_update(run_id)
        await manager.broadcast({"type": "run_started", "run_id": run_id, "kind": "protocol"})
        append_event(run_id, "run_started", {"kind": "protocol", "trace_id": trace_id})

        # Build plate state description for the agents
        plate_desc = _plate_desc()

        api_key = req.api_key or os.getenv("OPENAI_API_KEY")
        coordinator = build_pipeline(model=req.model, api_key=api_key)

        prompt = (
            f"Current plate state:\n{plate_desc}\n\n"
            f"Goal: {req.goal}\n\n"
            "Call task_protocol_agent first to generate the Protocol, "
            "then call task_prediction_agent with the plate state and the Protocol "
            "to get Predictions. Return the combined PipelineResult."
        )

        try:
            reply = await coordinator.ask(prompt)
            result = await reply.content()
        except Exception as exc:
            error = str(exc)
            finish_run(run_id, "failed", error=error)
            await _broadcast_run_update(run_id)
            append_event(run_id, "agent_error", {"error": error})
            await manager.broadcast({"type": "agent_error", "run_id": run_id, "error": error})
            return

        predictions_payload = {
            "type": "predictions",
            "run_id": run_id,
            "outcomes": [o.model_dump() for o in result.predictions.well_outcomes],
            "assessment": result.predictions.overall_assessment,
        }
        append_event(run_id, "predictions", predictions_payload)

        # Broadcast the predictions so the UI can show them as overlays BEFORE execution
        await manager.broadcast(predictions_payload)

        # Small pause so the user can read the predictions
        await asyncio.sleep(2.0)

        # Execute the protocol step by step with animation
        well_index = {wid: i for i, wid in enumerate(_well_id(i) for i in range(12))}
        for step in result.protocol.steps:
            src = well_index.get(step.source_id)
            dst = well_index.get(step.target_id)
            if src is None or dst is None:
                continue
            vol = min(step.volume_ul, _well_volumes[src], 260.0)
            _well_volumes[src] = round(_well_volumes[src] - vol, 2)
            _well_volumes[dst] = round(min(260.0, _well_volumes[dst] + vol), 2)
            event = {
                "type": "transfer",
                "run_id": run_id,
                "source": src,
                "target": dst,
                "volume_ul": vol,
                "step_reason": step.reason,
            }
            append_event(run_id, "transfer", event)
            await manager.broadcast(event)
            await asyncio.sleep(3.2)

        done_payload = {
            "type": "protocol_done",
            "run_id": run_id,
            "goal": result.protocol.goal,
            "assessment": result.predictions.overall_assessment,
            "steps": len(result.protocol.steps),
        }
        append_event(run_id, "protocol_done", done_payload)
        finish_run(
            run_id,
            "completed",
            result={
                "protocol": result.protocol.model_dump(),
                "predictions": result.predictions.model_dump(),
                "assessment": result.predictions.overall_assessment,
            },
        )
        await _broadcast_run_update(run_id)
        await manager.broadcast({
            "type": "protocol_done",
            "run_id": run_id,
            "goal": result.protocol.goal,
            "assessment": result.predictions.overall_assessment,
            "steps": len(result.protocol.steps),
        })


@app.post("/run-researched-protocol")
async def run_researched_protocol(req: RunResearchedProtocolRequest):
    """Search protocol sources, generate a real deck/protocol, then animate it."""
    record = create_run(
        "researched_protocol",
        req.model,
        req.model_dump(exclude={"api_key"}),
    )
    asyncio.create_task(_run_researched_protocol_task(req, record["id"]))
    return {"status": "started", "run_id": record["id"], "goal": req.goal}


async def _run_researched_protocol_task(req: RunResearchedProtocolRequest, run_id: str) -> None:
    from lab_feedback.researched_protocol import build_researched_protocol_agent

    with run_span(run_id, "researched_protocol", req.model) as trace_id:
        update_run(run_id, status="running", started_at=_now_iso(), trace_id=trace_id)
        await _broadcast_run_update(run_id)
        await manager.broadcast({"type": "run_started", "run_id": run_id, "kind": "researched_protocol"})
        append_event(run_id, "run_started", {"kind": "researched_protocol", "trace_id": trace_id})

        if not os.getenv("TAVILY_API_KEY"):
            error = "TAVILY_API_KEY is required for evidence-backed protocol generation."
            finish_run(run_id, "failed", error=error)
            await _broadcast_run_update(run_id)
            append_event(run_id, "agent_error", {"error": error})
            await manager.broadcast({"type": "agent_error", "run_id": run_id, "error": error})
            return

        api_key = req.api_key or os.getenv("OPENAI_API_KEY")
        agent = build_researched_protocol_agent(model=req.model, api_key=api_key)
        prompt = (
            f"Goal: {req.goal}\n\n"
            "Generate a real, evidence-backed protocol and a matching 12-well "
            "digital-twin deck. Then provide robot transfer steps to animate."
        )

        try:
            reply = await asyncio.wait_for(agent.ask(prompt), timeout=120)
            plan: ResearchedProtocolPlan = await reply.content()
        except Exception as exc:
            error = str(exc)
            finish_run(run_id, "failed", error=error)
            await _broadcast_run_update(run_id)
            append_event(run_id, "agent_error", {"error": error})
            await manager.broadcast({"type": "agent_error", "run_id": run_id, "error": error})
            return

        plate = _apply_researched_deck(plan)
        deck_payload = {
            "type": "plate_config",
            "run_id": run_id,
            "wells": plate,
            "title": plan.scientific_protocol.title,
            "abstract": plan.scientific_protocol.abstract,
            "references": plan.scientific_protocol.references,
            "limitations": plan.limitations,
        }
        append_event(run_id, "plate_config", deck_payload)
        await manager.broadcast(deck_payload)
        await asyncio.sleep(1.0)

        evidence_payload = {
            "type": "research_evidence",
            "run_id": run_id,
            "evidence": [item.model_dump() for item in plan.evidence],
        }
        append_event(run_id, "research_evidence", evidence_payload)
        await manager.broadcast(evidence_payload)

        predictions_payload = {
            "type": "predictions",
            "run_id": run_id,
            "outcomes": [o.model_dump() for o in plan.predictions.well_outcomes],
            "assessment": plan.predictions.overall_assessment,
        }
        append_event(run_id, "predictions", predictions_payload)
        await manager.broadcast(predictions_payload)
        await asyncio.sleep(2.0)

        well_index = {wid: i for i, wid in enumerate(_well_id(i) for i in range(12))}
        executed_steps = 0
        for step in plan.robot_protocol.steps:
            src = well_index.get(step.source_id)
            dst = well_index.get(step.target_id)
            if src is None or dst is None:
                continue
            vol = min(step.volume_ul, _well_volumes[src], 260.0)
            if vol <= 0:
                continue
            source_conc = _well_concentrations[src]
            target_conc = _well_concentrations[dst]
            target_before = _well_volumes[dst]
            _well_volumes[src] = round(_well_volumes[src] - vol, 2)
            _well_volumes[dst] = round(min(260.0, _well_volumes[dst] + vol), 2)
            if _well_volumes[dst] > 0:
                target_mass = target_conc * target_before
                source_mass = source_conc * vol
                _well_concentrations[dst] = round((target_mass + source_mass) / _well_volumes[dst], 6)
            event = {
                "type": "transfer",
                "run_id": run_id,
                "source": src,
                "target": dst,
                "volume_ul": vol,
                "step_reason": step.reason,
            }
            append_event(run_id, "transfer", event)
            await manager.broadcast(event)
            executed_steps += 1
            await asyncio.sleep(3.2)

        done_payload = {
            "type": "protocol_done",
            "run_id": run_id,
            "goal": plan.robot_protocol.goal,
            "assessment": plan.predictions.overall_assessment,
            "steps": executed_steps,
        }
        append_event(run_id, "protocol_done", done_payload)
        finish_run(
            run_id,
            "completed",
            result={
                "scientific_protocol": plan.scientific_protocol.model_dump(),
                "deck": [well.model_dump() for well in normalize_deck(plan.deck)],
                "protocol": plan.robot_protocol.model_dump(),
                "predictions": plan.predictions.model_dump(),
                "evidence": [item.model_dump() for item in plan.evidence],
                "limitations": plan.limitations,
                "assessment": plan.predictions.overall_assessment,
            },
        )
        await _broadcast_run_update(run_id)
        await manager.broadcast(done_payload)


@app.post("/run-agent")
async def run_agent(req: RunAgentRequest):
    """Start an agent experiment run (non-blocking — returns immediately)."""
    record = create_run(
        "feedback",
        req.model,
        req.model_dump(exclude={"api_key"}),
    )
    asyncio.create_task(_run_agent_task(req, record["id"]))
    return {"status": "started", "run_id": record["id"], "model": req.model}


async def _run_agent_task(req: RunAgentRequest, run_id: str) -> None:
    from autogen.beta import Agent
    from autogen.beta.config import OpenAIConfig

    with run_span(run_id, "feedback", req.model) as trace_id:
        update_run(run_id, status="running", started_at=_now_iso(), trace_id=trace_id)
        await _broadcast_run_update(run_id)
        await manager.broadcast({"type": "run_started", "run_id": run_id, "kind": "feedback"})
        append_event(run_id, "run_started", {"kind": "feedback", "trace_id": trace_id})

        api_key = req.api_key or os.getenv("OPENAI_API_KEY")
        agent = Agent(
            "lab-ui-agent",
            prompt=(
                "You are a lab automation agent controlling a visual pipetting robot. "
                "You have these tools:\n"
                "- prepare_enzyme_assay: sets up a dilution series and animates transfers\n"
                "- read_enzyme_plate: reads absorbance and broadcasts results\n"
                "- visual_transfer: transfer between any two wells by 0-based index\n"
                "- get_visual_plate_state: see current well volumes\n\n"
                f"Task: {req.task}\n\n"
                "Always animate your actions using the visual tools. "
                f"Run at most {req.max_cycles} prepare+read cycles."
            ),
            config=OpenAIConfig(model=req.model, api_key=api_key),
            tools=[prepare_enzyme_assay, read_enzyme_plate, visual_transfer, get_visual_plate_state],
            middleware=agent_telemetry("lab-ui-agent", req.model),
        )
        try:
            reply = await agent.ask("Begin the experiment.")
            report = await _reply_body(reply)
            result = {"report": report}
            append_event(run_id, "agent_done", result)
            finish_run(run_id, "completed", result=result)
            await _broadcast_run_update(run_id)
            await manager.broadcast({
                "type": "agent_done",
                "run_id": run_id,
                "report": report,
            })
        except Exception as exc:
            error = str(exc)
            append_event(run_id, "agent_error", {"error": error})
            finish_run(run_id, "failed", error=error)
            await _broadcast_run_update(run_id)
            await manager.broadcast({"type": "agent_error", "run_id": run_id, "error": error})


class TransferRequest(BaseModel):
    source: int
    target: int
    volume_ul: float = 50.0


@app.post("/transfer")
async def manual_transfer(req: TransferRequest):
    """Manually trigger a transfer (human override via REST)."""
    await manager.broadcast({
        "type": "transfer",
        "source": req.source,
        "target": req.target,
        "volume_ul": req.volume_ul,
    })
    return {"status": "ok"}


@app.post("/reset")
async def reset_plate():
    global _well_volumes, _well_samples, _well_colors, _well_concentrations, _well_roles, plate_reader, liquid_handler
    _well_volumes = [200.0] * 12
    _well_samples = list(SAMPLE_NAMES)
    _well_colors = list(WELL_COLORS)
    _well_concentrations = [0.0] * 12
    _well_roles = ["source", "source", "source", "control", "destination", "destination"] * 2
    plate_reader = PlateReader(noise_level=0.02, seed=42)
    liquid_handler = LiquidHandler()
    await manager.broadcast({"type": "reset"})
    return {"status": "reset"}


@app.get("/status")
async def status():
    return {
        "wells": _plate_state(),
        "experiment_cycles": len(plate_reader.history),
    }


@app.get("/runs")
async def runs(limit: int = 25):
    return {"runs": list_runs(limit=limit)}


@app.get("/runs/{run_id}")
async def run_detail(run_id: str):
    record = get_run(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return record


@app.get("/runs/{run_id}/trace")
async def run_trace(run_id: str):
    record = get_run(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return {"run_id": run_id, "trace_id": record.get("trace_id"), "spans": get_trace(record.get("trace_id"))}


if __name__ == "__main__":
    uvicorn.run("backend:app", host="0.0.0.0", port=8001, reload=False)
