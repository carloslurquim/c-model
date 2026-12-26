"""Feature-gated experimental modules."""

EXPERIMENTS = {
    "agent_loop": "bounded plan and tool loop for Ollama",
    "python_plugins": "sandboxed Python plugin processes",
    "remote_tools": "explicit remote tool allowlist",
}

RISK = {
    "agent_loop": "medium",
    "python_plugins": "high",
    "remote_tools": "high",
}
