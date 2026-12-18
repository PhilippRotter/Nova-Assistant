"""Shared configuration."""
DOMAIN = "nova_assistant"
DEFAULTS = {
    "url": "http://localhost:11434",
    "router_model": "qwen3.5:4b",
    "router_prompt": "legacy",
    "prompt_profiles": [],
    "knowledge_model": "qwen3.5:4b",
    "context": 4096,
    "keep_alive": -1,
    "timeout": 25,
    "max_routes": 3,
    "history": 2,
    "allow_knowledge": False,
    "allow_control": False,
    "exposure": "assist",
    "rules": [],
    "diagnostic_days": 7,
    "diagnostic_text": False,
    "knowledge_agent": "",
    "allow_routines": False,
    "confirm_semantic_writes": True,
    "semantic_lighting": "shadow",
    "semantic_light_hint": "",
    "frigate_url": "",
    "frigate_username": "",
    "frigate_password": "",
}
PLATFORMS = ["conversation"]
