from autogen import ConversableAgent

from .llm_config import gemini_llm_config


CHAT_AGENT_SYSTEM_PROMPT = """You are a concise science assistant. Answer directly. If the user asks about protocol version state, explain it from the provided context only. If the user asks whether a similar saved protocol exists, use search_saved_protocols. If the user asks to improve, optimize, iterate, refine, or make the active protocol better, use iterate_protocol. Do not generate a new protocol unless explicitly asked."""


def build_chat_agent() -> ConversableAgent:
    return ConversableAgent(
        name="chat_agent",
        system_message=CHAT_AGENT_SYSTEM_PROMPT,
        llm_config=gemini_llm_config(),
        human_input_mode="NEVER",
        code_execution_config=False,
    )
