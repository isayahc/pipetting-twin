PROTOCOL_PROMPT_TRIGGERS = [
    "generate protocol",
    "create protocol",
    "write protocol",
    "draft protocol",
    "protocol for",
    "revise protocol",
    "modify protocol",
    "update protocol",
    "change protocol",
]

VERSION_QUESTION_TRIGGERS = [
    "what version",
    "current version",
    "which version",
]


def is_protocol_prompt(prompt: str) -> bool:
    normalized = prompt.lower()
    return any(phrase in normalized for phrase in PROTOCOL_PROMPT_TRIGGERS)


def is_version_question(prompt: str) -> bool:
    normalized = prompt.lower()
    return any(phrase in normalized for phrase in VERSION_QUESTION_TRIGGERS)
