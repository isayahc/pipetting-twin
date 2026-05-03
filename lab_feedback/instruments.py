"""Mock lab instrument simulators — the physical dimension of the feedback loop.

These classes simulate real hardware behaviour without any actual equipment.
The PlateReader uses hidden Michaelis-Menten kinetics; the LiquidHandler
prepares substrate dilution series that the reader then measures.
"""

from __future__ import annotations

import random
from typing import Optional


class PlateReader:
    """Simulates a UV/Vis absorbance plate reader (e.g. a BMG CLARIOstar).

    Internally models enzyme kinetics with the Michaelis-Menten equation:

        absorbance = Vmax * [S] / (Km + [S])

    The true Km and Vmax are hidden — the agent must discover Km empirically
    through iterative plate reads.
    """

    _TRUE_VMAX: float = 1.5   # au  — hidden from the agent
    _TRUE_KM: float = 0.25    # mM  — what the agent is trying to find

    def __init__(self, noise_level: float = 0.02, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)
        self.noise_level = noise_level
        self.history: list[dict] = []

    def read(self, concentrations: list[float], wavelength_nm: int = 450) -> dict:
        """Return a dict of well → reading for the supplied concentrations.

        Each reading contains the substrate concentration and the measured
        absorbance (signal + Gaussian noise).
        """
        readings: dict[str, dict] = {}
        for i, conc in enumerate(concentrations):
            row = chr(65 + i // 12)          # A–H
            col = (i % 12) + 1               # 1–12
            well = f"{row}{col}"

            signal = self._TRUE_VMAX * conc / (self._TRUE_KM + conc)
            noise = self._rng.gauss(0, self.noise_level)
            readings[well] = {
                "concentration_mM": round(conc, 6),
                "absorbance": round(max(0.0, signal + noise), 4),
            }

        self.history.append(
            {
                "cycle": len(self.history) + 1,
                "wavelength_nm": wavelength_nm,
                "n_wells": len(concentrations),
                "readings": readings,
            }
        )
        return readings


class LiquidHandler:
    """Simulates a liquid-handling robot (e.g. an Opentrons OT-2).

    Generates substrate dilution series and tracks what is currently on the
    active plate so the plate reader knows which concentrations to measure.
    """

    def __init__(self) -> None:
        self.history: list[dict] = []
        self._current_concentrations: list[float] = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def prepare_plate(
        self,
        start_conc: float,
        end_conc: float,
        n_points: int = 8,
        log_scale: bool = True,
    ) -> dict:
        """Prepare a substrate dilution series and load it onto the plate reader.

        Args:
            start_conc: Lowest substrate concentration in mM.
            end_conc: Highest substrate concentration in mM.
            n_points: Number of dilution points (wells). Capped at 96.
            log_scale: Space concentrations logarithmically (recommended for
                       wide ranges).

        Returns:
            A dict with ``plate_id`` and the list of ``concentrations`` (mM).
        """
        n_points = min(max(n_points, 2), 96)

        if log_scale and start_conc > 0 and end_conc > 0:
            concs = [
                round(
                    start_conc * (end_conc / start_conc) ** (i / (n_points - 1)),
                    6,
                )
                for i in range(n_points)
            ]
        else:
            step = (end_conc - start_conc) / (n_points - 1)
            concs = [round(start_conc + i * step, 6) for i in range(n_points)]

        plate_id = f"PLT-{len(self.history) + 1:03d}"
        entry = {
            "plate_id": plate_id,
            "concentrations_mM": concs,
            "log_scale": log_scale,
        }
        self.history.append(entry)
        self._current_concentrations = concs
        return entry

    @property
    def current_concentrations(self) -> list[float]:
        """Concentrations on the currently loaded plate."""
        return list(self._current_concentrations)
