"""Feedback agent that drives the closed-loop lab automation cycle.

The agent iterates between two instruments:

  LiquidHandler  →  prepare_plate()   (physical: load concentrations)
  PlateReader    →  read_plate()       (physical: measure absorbance)
  Agent (LLM)    →  interpret + decide (intelligence: adjust next range)
  …repeat…

The hidden ground truth is Km = 0.25 mM (Michaelis constant).
The agent does not know this and must converge on it experimentally.
"""

from __future__ import annotations

import asyncio

from autogen.beta import Agent
from autogen.beta.config import OpenAIConfig

from .telemetry import agent_telemetry
from .tools import get_experiment_history, prepare_plate, read_plate, reset_instruments

# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """\
You are a lab automation AI running a closed-loop enzyme kinetics experiment.

## Objective
Estimate the Michaelis constant (Km) of the enzyme — the substrate
concentration (in mM) at which the reaction velocity is exactly half of
Vmax.  The Michaelis-Menten equation is:

    absorbance ≈ Vmax × [S] / (Km + [S])

At [S] = Km the absorbance is Vmax / 2.

## Instruments
- `prepare_plate(start_conc, end_conc, n_points, log_scale)` — tells the
  liquid handler to load a new dilution series onto the plate.
- `read_plate(wavelength_nm)` — reads absorbance from the plate reader.
- `get_experiment_history()` — retrieves all past cycles for trend analysis.

## Strategy
1. Start broad: prepare a log-scale series from 0.01 to 10 mM, 8 points.
2. Read the plate; identify the concentration range where absorbance is
   near Vmax / 2 (the inflection zone).
3. Zoom in: prepare a new plate focused on that inflection zone.
4. Repeat up to {max_cycles} total cycles.
5. After your final cycle, report:
   - Your Km estimate (mM) with reasoning
   - Your Vmax estimate (au)
   - The cycle-by-cycle logic you used

## Rules
- Always call prepare_plate before read_plate.
- Keep n_points ≤ 12 per cycle to be realistic with consumables.
- Commit to a final Km estimate even if uncertain — give your best number.
"""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def build_agent(
    model: str = "gpt-4o-mini",
    max_cycles: int = 4,
    api_key: str | None = None,
) -> Agent:
    """Construct and return a configured lab feedback agent.

    Args:
        model: OpenAI model name (default ``gpt-4o-mini``).
        max_cycles: Maximum number of instrument feedback cycles the agent
                    may run before reporting its final estimate.
        api_key: OpenAI API key. If None, falls back to ``OPENAI_API_KEY``
                 env variable.

    Returns:
        An ``Agent`` ready to call ``agent.ask(...)``.
    """
    config_kwargs: dict = {"model": model}
    if api_key:
        config_kwargs["api_key"] = api_key

    return Agent(
        "lab-feedback-agent",
        prompt=_SYSTEM_PROMPT.format(max_cycles=max_cycles),
        config=OpenAIConfig(**config_kwargs),
        tools=[prepare_plate, read_plate, get_experiment_history],
        middleware=agent_telemetry("lab-feedback-agent", model),
    )


async def run_feedback_loop(
    model: str = "gpt-4o-mini",
    max_cycles: int = 4,
    api_key: str | None = None,
    fresh_instruments: bool = True,
) -> str:
    """Run a full closed-loop feedback experiment and return the final report.

    Args:
        model: OpenAI model to use.
        max_cycles: Cap on instrument cycles.
        api_key: Optional OpenAI API key override.
        fresh_instruments: If True, reset instrument state before the run so
                           history from previous calls does not bleed in.

    Returns:
        The agent's final report as a plain string.
    """
    if fresh_instruments:
        reset_instruments()

    agent = build_agent(model=model, max_cycles=max_cycles, api_key=api_key)

    reply = await agent.ask(
        f"Run a closed-loop enzyme assay. Use at most {max_cycles} instrument "
        "cycles to estimate the Km of the enzyme. Then give your final report."
    )
    return reply.body
