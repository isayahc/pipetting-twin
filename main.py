"""Entry point — run the closed-loop lab automation feedback demo."""

import asyncio
import os

from dotenv import load_dotenv

from lab_feedback.agent import run_feedback_loop

load_dotenv()  # reads OPENAI_API_KEY from .env if present


async def main() -> None:
    print("=" * 60)
    print("  Lab Automation Feedback Loop — AG2 Demo")
    print("=" * 60)
    print("Objective : estimate the enzyme Km (true value: 0.25 mM)")
    print("Max cycles: 4  |  Instrument: mock PlateReader + LiquidHandler")
    print("-" * 60)

    report = await run_feedback_loop(
        model="gpt-4o-mini",
        max_cycles=4,
    )

    print("\n=== Agent Final Report ===")
    print(report)


if __name__ == "__main__":
    asyncio.run(main())
