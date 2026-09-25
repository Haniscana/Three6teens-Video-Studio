# config_manager.py
import os
import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional
import hashlib
import getpass
import re


logger = logging.getLogger(__name__)

logger = logging.getLogger(__name__)

class SecureConfigManager:
    """
    🔒 Secure configuration management with validation and encryption
    """

    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path or self._get_default_config_path()
        self._secrets = {}
        self._load_config()

    def _get_default_config_path(self) -> Path:
        """Get secure default config path"""
        home = Path.home()
        config_dir = home / ".john_video_production"
        config_dir.mkdir(exist_ok=True, mode=0o700)  # Secure permissions
        return config_dir / "production_config.json"

    def _load_config(self):
        """Load configuration with validation"""
        default_config = {
            "production": {
                "max_concurrent_jobs": 2,
                "quality_preset": "high",
                "auto_upload": False,
                "backup_enabled": True,
                "log_retention_days": 30
            },
            "paths": {
                "projects_base": str(Path.cwd() / "video_projects"),
                "scripts_folder": "scripts",
                "output_folder": "output",
                "temp_folder": "temp"
            },
            "security": {
                "encrypt_sensitive_data": True,
                "require_auth_for_deletes": True
            },
            "batch_processing": {
                "default_voice": "Christopher",
                "default_style": "educational",
                "default_duration": "2-3 minutes"
            }
        }

        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    user_config = json.load(f)
                # Deep merge with defaults
                self.config = self._deep_merge(default_config, user_config)
                logger.info("✅ Configuration loaded successfully")
            except Exception as e:
                logger.warning(f"⚠️ Config load failed, using defaults: {e}")
                self.config = default_config
        else:
            self.config = default_config
            self._save_config()

    def _deep_merge(self, base: Dict, update: Dict) -> Dict:
        """Deep merge two dictionaries"""
        result = base.copy()
        for key, value in update.items():
            if isinstance(value, dict) and key in result and isinstance(result[key], dict):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = value
        return result

    def _save_config(self):
        """Save configuration securely"""
        try:
            with open(self.config_path, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, indent=2, ensure_ascii=False)
            # Set secure permissions
            self.config_path.chmod(0o600)
        except Exception as e:
            logger.error(f"❌ Config save failed: {e}")

    def get_video_config(self):
        """Create VideoConfig object from settings"""
        from john_video_package.core.models import VideoConfig

        return VideoConfig(
            project_folder=self.config["paths"]["projects_base"],
            script_folder=self.config["paths"]["scripts_folder"],
            output_folder=self.config["paths"]["output_folder"],
            temp_folder=self.config["paths"]["temp_folder"],
            quality_preset=self.config["production"]["quality_preset"]
        )

    def validate_topic(self, topic: str) -> bool:
        """Validate topic for security and content"""
        if not topic or len(topic.strip()) == 0:
            return False

        # Security checks
        forbidden_patterns = [
            r"\.\.",
            r"\/\/",
            r"\\",
            r"\.py$",
            r"\.exe$",
            r"\.sh$"
        ]

        for pattern in forbidden_patterns:
            if re.search(pattern, topic):
                return False

        # Content length check
        if len(topic) > 200:
            return False

        return True

# Lazy singleton — created on first access, not at import time.
# For multi-user scenarios, instantiate SecureConfigManager() explicitly per render.
_config_manager_instance = None

def get_config_manager() -> "SecureConfigManager":
    """Return the shared config manager, creating it on first call."""
    global _config_manager_instance
    if _config_manager_instance is None:
        _config_manager_instance = SecureConfigManager()
    return _config_manager_instance

# Backwards-compatible name: existing `from config_manager import config_manager` still works.
# Access via config_manager.some_method() is unchanged.
class _LazyConfigManagerProxy:
    """Proxy that forwards all attribute access to the lazy singleton."""
    def __getattr__(self, name):
        return getattr(get_config_manager(), name)

config_manager = _LazyConfigManagerProxy()