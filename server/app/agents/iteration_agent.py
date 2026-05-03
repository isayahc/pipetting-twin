from autogen import ConversableAgent

from .llm_config import gemini_llm_config


ITERATION_AGENT_SYSTEM_PROMPT = """You improve an existing structured protocol. Return a complete protocol object plus a concise iterationSummary. If target components are specified, only change those components and preserve all other fields semantically unchanged. Do not call tools. Do not invent new references; preserve or revise references only when explicitly requested or when evidence context supports the change.

IMPORTANT: You MUST respond with ONLY a valid JSON object with two keys: "protocol" (matching the Protocol schema) and "iterationSummary" (a string). No markdown, no explanation, no preamble."""


def build_iteration_agent() -> ConversableAgent:
    return ConversableAgent(
        name="iteration_agent",
        system_message=ITERATION_AGENT_SYSTEM_PROMPT,
        llm_config=gemini_llm_config(),
        human_input_mode="NEVER",
        code_execution_config=False,
    )
