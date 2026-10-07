"""
Provider credential status.

This module reports whether providers appear configured.
It never returns credential values.
"""

import os

from john_video_package.config.env_loader import load_environment
from john_video_package.config.provider_registry import get_providers


def _has_value(name: str) -> bool:
    return bool(os.getenv(name, "").strip())


def get_provider_status():
    load_environment()

    statuses = []

    for provider in get_providers():
        if provider.credential_type == "none":
            configured = True
            status = "available"

        elif provider.credential_type == "oauth":
            try:
                from john_video_package.config.token_config import (
                    list_available_accounts,
                )

                accounts = list_available_accounts()
                configured = bool(accounts)
                status = "connected" if configured else "not configured"
            except Exception:
                configured = False
                status = "not configured"

        else:
            if provider.any_credential:
                configured = any(
                    _has_value(env_name)
                    for env_name in provider.credential_env_vars
                )
            else:
                configured = all(
                    _has_value(env_name)
                    for env_name in provider.credential_env_vars
                )

            status = "configured" if configured else "not configured"

        statuses.append(
            {
                "name": provider.name,
                "category": provider.category,
                "status": status,
                "configured": configured,
            }
        )

    return statuses
