import yaml
from pathlib import Path

# Minimal default config
default_config = {
    "output_folder": "output",
    "temp_folder": "temp",
    "log_level": "INFO",

    # LLM settings
    "models": {
        "primary": "groq",
        "providers": {
            "groq": {"enabled": True},
            "cerebras": {"enabled": True},
            "sambanova": {"enabled": True},
            "gemini": {"enabled": True},
            "cloudflare": {"enabled": True},
            "openrouter": {"enabled": True},
            "ollama": {"enabled": True},
        },
        "fallback_order": [
            "groq",
            "cerebras",
            "sambanova",
            "gemini",
            "cloudflare",
            "openrouter",
            "ollama",
        ],
    },

    # Pipeline rules
    "rules": {
        "max_latency_seconds": 8,
        "min_output_length": 200
    },

    # Output
    "output": {
        "format": "plain_text"
    }
}


def load_config(path: str = "config.yaml"):
    config_path = Path(path)

    if not config_path.exists():
        print(" Using default config")
        return default_config

    try:
        with open(config_path, "r") as f:
            data = yaml.safe_load(f) or {}
            return {**default_config, **data}
    except Exception as e:
        print(f" Config load failed: {e}")
        return default_config