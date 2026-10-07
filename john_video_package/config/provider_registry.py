"""
Central registry of external services used by John Video.

This module contains provider metadata only.
It never stores or exposes credential values.

Credential metadata
-------------------
`credential_env_vars` remains the single source of truth for WHICH
environment variables a provider uses (provider_status.py depends on it,
including the `any_credential` semantics).  The optional fields below only
describe HOW the user obtains/enters them:

    credential_label       human-readable name of the credential
    credential_url         official page where it is created (https only)
    credential_url_label   text of the "get it here" link in the GUI
    field_meta             per-variable overrides (label, secret, hint, kind)

`ProviderDefinition.fields()` merges the two, in `credential_env_vars` order.
"""

from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class CredentialField:
    env_var: str
    label: str
    secret: bool = True      # secret -> masked in the GUI
    hint: str = ""
    kind: str = "text"       # "text" | "port"


@dataclass(frozen=True)
class ProviderDefinition:
    name: str
    category: str
    credential_env_vars: Tuple[str, ...]
    credential_type: str = "api_key"
    optional: bool = True
    any_credential: bool = False
    credential_label: str = ""
    credential_url: Optional[str] = None
    credential_url_label: str = ""
    field_meta: Tuple[CredentialField, ...] = ()

    def __post_init__(self):
        unknown = {f.env_var for f in self.field_meta} - set(self.credential_env_vars)
        if unknown:
            raise ValueError(
                f"{self.name}: field_meta references variables not in "
                f"credential_env_vars: {sorted(unknown)}"
            )
        if self.credential_url and not self.credential_url.startswith("https://"):
            raise ValueError(f"{self.name}: credential_url must be https")

    def fields(self) -> Tuple[CredentialField, ...]:
        """One CredentialField per env var, in credential_env_vars order."""
        overrides = {f.env_var: f for f in self.field_meta}
        single = len(self.credential_env_vars) == 1
        result = []
        for env_name in self.credential_env_vars:
            field = overrides.get(env_name)
            if field is None:
                label = self.credential_label if (single and self.credential_label) else env_name
                field = CredentialField(env_name, label)
            result.append(field)
        return tuple(result)


PROVIDERS = (
    # AI / LLM
    ProviderDefinition(
        "Groq",
        "AI / LLM",
        ("GROQ_API_KEY",),
        credential_label="API key",
        credential_url="https://console.groq.com/keys",
        credential_url_label="Get API key",
    ),
    ProviderDefinition(
        "Cerebras",
        "AI / LLM",
        ("CEREBRAS_API_KEY",),
        credential_label="API key",
        credential_url="https://cloud.cerebras.ai/",
        credential_url_label="Get API key",
    ),
    ProviderDefinition(
        "SambaNova",
        "AI / LLM",
        ("SAMBANOVA_API_KEY",),
        credential_label="API key",
        credential_url="https://cloud.sambanova.ai/apis",
        credential_url_label="Get API key",
    ),
    ProviderDefinition(
        "Gemini",
        "AI / LLM",
        ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_AI_API_KEY"),
        any_credential=True,
        credential_label="API key (any one)",
        credential_url="https://aistudio.google.com/apikey",
        credential_url_label="Get API key",
    ),
    ProviderDefinition(
        "Cloudflare",
        "AI / LLM",
        ("CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"),
        credential_label="Account ID and API token",
        credential_url="https://dash.cloudflare.com/profile/api-tokens",
        credential_url_label="Get API token",
        field_meta=(
            CredentialField(
                "CLOUDFLARE_ACCOUNT_ID",
                "Account ID",
                secret=False,
                hint="An identifier, not a secret. Shown in the Cloudflare dashboard.",
            ),
            CredentialField(
                "CLOUDFLARE_API_TOKEN",
                "API token",
                hint="Create it on the API Tokens page (link above).",
            ),
        ),
    ),
    ProviderDefinition(
        "OpenRouter",
        "AI / LLM",
        ("OPENROUTER_API_KEY",),
        credential_label="API key",
        credential_url="https://openrouter.ai/keys",
        credential_url_label="Get API key",
    ),
    ProviderDefinition(
        "OpenAI",
        "AI / LLM",
        ("OPENAI_API_KEY",),
        credential_label="API key",
        credential_url="https://platform.openai.com/api-keys",
        credential_url_label="Get API key",
    ),
    ProviderDefinition(
        "Hugging Face",
        "AI / Models",
        ("HUGGING_FACE_TOKEN",),
        credential_label="Access token",
        credential_url="https://huggingface.co/settings/tokens",
        credential_url_label="Get access token",
    ),
    ProviderDefinition(
        "Ollama",
        "AI / Local",
        ("OLLAMA_HOST", "OLLAMA_MODEL"),
        # Local server configuration, not an API-key provider.
        # provider_status treats any type other than "none"/"oauth" as an
        # env-var check, so its behaviour is unchanged.
        credential_type="local",
        credential_label="Local server settings",
        credential_url="https://ollama.com/download",
        credential_url_label="Get Ollama",
        field_meta=(
            CredentialField(
                "OLLAMA_HOST",
                "Server address",
                secret=False,
                hint="Address of your Ollama server.",
            ),
            CredentialField(
                "OLLAMA_MODEL",
                "Model name",
                secret=False,
                hint="Model name as listed by `ollama list`.",
            ),
        ),
    ),

    # Media
    ProviderDefinition(
        "Pexels",
        "Media",
        ("PEXELS_API_KEY",),
        credential_label="API key",
        credential_url="https://www.pexels.com/api/",
        credential_url_label="Get API key",
    ),
    ProviderDefinition(
        "Pixabay",
        "Media",
        ("PIXABAY_API_KEY",),
        credential_label="API key",
        credential_url="https://pixabay.com/api/docs/",
        credential_url_label="Get API key",
    ),
    ProviderDefinition(
        "Unsplash",
        "Media",
        ("UNSPLASH_ACCESS_KEY",),
        # Only the Access Key is needed for public-scope requests (search,
        # photo lookup). The Secret Key is only used for the OAuth flow that
        # acts on behalf of an Unsplash user, which this project does not do.
        credential_label="Access Key",
        credential_url="https://unsplash.com/developers",
        credential_url_label="Get Access Key",
        field_meta=(
            CredentialField(
                "UNSPLASH_ACCESS_KEY",
                "Access Key",
                hint="Use the application's Access Key (not the Secret Key).",
            ),
        ),
    ),
    ProviderDefinition("Wikimedia", "Media", (), credential_type="none"),

    # Publishing
    ProviderDefinition(
        "YouTube",
        "Publishing",
        (),
        credential_type="oauth",
    ),
    # No verified official credential page: link intentionally omitted.
    ProviderDefinition(
        "Rumble",
        "Publishing",
        ("RUMBLE_API_KEY",),
        credential_label="API key",
    ),

    # Other integrations
    ProviderDefinition(
        "Discord",
        "Integrations",
        ("DISCORD_BOT_TOKEN",),
        credential_label="Bot token",
        credential_url="https://discord.com/developers/applications",
        credential_url_label="Get bot token",
    ),
    ProviderDefinition(
        "Email",
        "Integrations",
        ("EMAIL_FROM", "EMAIL_APP_PASSWORD", "EMAIL_SMTP", "EMAIL_PORT", "EMAIL_TO"),
        credential_label="SMTP settings and app password",
        # Google's official app-password page. Only relevant if the SMTP
        # server is Gmail; the label says so explicitly.
        credential_url="https://myaccount.google.com/apppasswords",
        credential_url_label="Create a Gmail app password",
        field_meta=(
            CredentialField(
                "EMAIL_FROM",
                "Sender address",
                secret=False,
            ),
            CredentialField(
                "EMAIL_APP_PASSWORD",
                "App password",
                hint="An app-specific password, not your normal account password.",
            ),
            CredentialField(
                "EMAIL_SMTP",
                "SMTP server",
                secret=False,
                hint="Hostname of your mail provider's SMTP server.",
            ),
            CredentialField(
                "EMAIL_PORT",
                "SMTP port",
                secret=False,
                hint="Port number of the SMTP server.",
                kind="port",
            ),
            CredentialField(
                "EMAIL_TO",
                "Recipient address",
                secret=False,
            ),
        ),
    ),
)


def get_providers():
    return PROVIDERS


def get_provider(name: str) -> ProviderDefinition:
    normalized = name.strip().casefold()

    for provider in PROVIDERS:
        if provider.name.casefold() == normalized:
            return provider

    raise KeyError(f"Unknown provider: {name!r}")