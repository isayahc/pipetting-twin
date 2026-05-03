"""AG2 @tool wrappers for the mock lab instruments.

These are the tools the feedback agent calls. Each function bridges the
intelligence dimension (the LLM) to the physical dimension (the simulators).

Instrument singletons are module-level so all tool calls within a session
share the same state — exactly how real lab software works.
"""

from __future__ import annotations

from autogen.beta import tool

from .instruments import LiquidHandler, PlateReader

# ---------------------------------------------------------------------------
# Shared instrument instances — one plate reader, one liquid handler per run.
# ---------------------------------------------------------------------------
plate_reader = PlateReader(noise_level=0.02, seed=42)
liquid_handler = LiquidHandler()


def reset_instruments(noise_level: float = 0.02, seed: int | None = 42) -> None:
    """Reset both instruments to a clean state (useful between test runs)."""
    global plate_reader, liquid_handler
    plate_reader = PlateReader(noise_level=noise_level, seed=seed)
    liquid_handler = LiquidHandler()


# ---------------------------------------------------------------------------
# Tool definitions
# ---------------------------------------------------------------------------


@tool
def prepare_plate(
    start_conc: float,
    end_conc: float,
    n_points: int = 8,
    log_scale: bool = True,
) -> dict:
    """Command the liquid handler to prepare a substrate dilution series on a new plate.

    Use this to define which substrate concentrations will be read on the next
    call to read_plate. Call this before every read_plate call.

    Args:
        start_conc: Lowest substrate concentration in mM (e.g. 0.01).
        end_conc: Highest substrate concentration in mM (e.g. 10.0).
        n_points: Number of wells / dilution steps. Defaults to 8. Max 96.
        log_scale: Space concentrations on a log scale (True, recommended for
                   wide ranges) or linear scale (False).

    Returns:
        plate_id (str) and concentrations_mM (list[float]) loaded onto the plate.
    """
    return liquid_handler.prepare_plate(start_conc, end_conc, n_points, log_scale)


@tool
def read_plate(wavelength_nm: int = 450) -> dict:
    """Read absorbance from the plate reader for the currently loaded plate.

    The plate reader scans each well and returns absorbance at the chosen
    wavelength. You must call prepare_plate first to load a plate.

    Args:
        wavelength_nm: Detection wavelength in nm. Default is 450 nm.

    Returns:
        Dict mapping well label (e.g. "A1") to
        {"concentration_mM": float, "absorbance": float}.
        Returns {"error": str} if no plate has been prepared yet.
    """
    concs = liquid_handler.current_concentrations
    if not concs:
        return {"error": "No plate loaded. Call prepare_plate before read_plate."}
    return plate_reader.read(concs, wavelength_nm)


@tool
def get_experiment_history() -> list[dict]:
    """Return the complete reading history for this experimental session.

    Each entry is one plate-read cycle and contains:
    - cycle (int): cycle number
    - wavelength_nm (int)
    - n_wells (int)
    - readings (dict): well → {concentration_mM, absorbance}

    Use this to review trends across multiple feedback cycles and check
    whether your Km estimate is converging.
    """
    return plate_reader.history
