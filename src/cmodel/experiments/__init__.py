"""Feature-gated experimental modules."""

EXPERIMENTS = {
    "agent_loop": "bounded plan and tool loop for Ollama",
    "python_plugins": "sandboxed Python plugin processes",
    "remote_tools": "explicit remote tool allowlist",
    "browser": "experimental browser and CDP tools",
    "jobs": "experimental jobs.spawn execution",
    "api": "experimental loopback HTTP API",
    "beta": "Beta diagnostics and unstable APIs",
}

RISK = {
    "agent_loop": "medium",
    "python_plugins": "high",
    "remote_tools": "high",
    "browser": "high",
    "jobs": "medium",
    "api": "medium",
    "beta": "medium",
}
