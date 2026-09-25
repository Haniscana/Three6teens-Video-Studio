"""
provider_router.py
====================
Deterministic bridge: SearchPlan -> ProviderRequestCollection.

Zero reasoning, zero LLM calls, zero networking, zero ranking. Routing is
purely capability-driven: each provider declares what asset types and
modalities it serves well, and the router matches SearchStrategy requirements
against that table. No provider is ever preferred by list order.

Consumed by (future): CandidateCollector.
Produces: scene_data["provider_requests"], read by nothing yet (shadow mode).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple, Optional

from .query_synthesizer import SearchPlan, SearchStrategy

__all__ = ["ProviderCapability", "ProviderRequest", "ProviderRequestCollection", "ProviderRouter"]

# ---------------------------------------------------------------------------
# Capability declarations — the ONLY place provider knowledge lives.
# Adding a provider = one entry here + one adapter (adapter built later,
# in the retrieval-execution phase, not in this router).
# ---------------------------------------------------------------------------

@dataclass
class ProviderCapability:
    name: str
    asset_types: Set[str]                  # {"video", "image"}
    modality_affinity: Dict[str, float]    # modality -> strength 0.0-1.0
    max_recommended_per_request: int = 15


_DEFAULT_CAPABILITIES: List[ProviderCapability] = [
    ProviderCapability(
        name="pixabay", asset_types={"video", "image"},
        modality_affinity={"live_footage": 0.9, "cgi": 0.3, "infographic": 0.2},
    ),
    ProviderCapability(
        name="pexels", asset_types={"video", "image"},
        modality_affinity={"live_footage": 0.9, "cgi": 0.25},
    ),
    ProviderCapability(
        name="wikimedia", asset_types={"image", "video"},
        modality_affinity={
            "historical_artwork": 0.95, "map": 0.9, "diagram": 0.85,
            "medical_illustration": 0.8, "technical_illustration": 0.7,
            "microscopy": 0.7, "scientific_animation": 0.6, "infographic": 0.5,
            "symbolic_imagery": 0.4,
        },
    ),
    ProviderCapability(
        name="openi", asset_types={"image"},
        modality_affinity={
            "symbolic_imagery": 0.8, "technical_illustration": 0.75,
            "medical_illustration": 0.7, "infographic": 0.6, "cgi": 0.4,
        },
    ),
    ProviderCapability(
        name="unsplash", asset_types={"image"},
        modality_affinity={"live_footage": 0.6},
    ),
]

_MAX_PROVIDERS_PER_STRATEGY = 3  # caps fan-out; not a ranking decision, just a request-volume bound


@dataclass
class ProviderRequest:
    provider: str
    query: str
    asset_type: str
    modality: str
    priority: int
    expected_result_count: int
    options: Dict = field(default_factory=dict)


@dataclass
class ProviderRequestCollection:
    requests: List[ProviderRequest] = field(default_factory=list)
    metadata: Dict = field(default_factory=dict)


class ProviderRouter:
    """Pure, deterministic. No I/O, no reasoning, no provider calls."""

    def __init__(self, capabilities: Optional[List[ProviderCapability]] = None):
        self.capabilities = capabilities or _DEFAULT_CAPABILITIES

    def route(
            self,
            search_plan: SearchPlan,
            video_provider_domain: str = "general",
            medical: Optional[bool] = None,
    ) -> ProviderRequestCollection:
        """Route under the authoritative video provider domain.

        ``medical`` remains a compatibility keyword for older callers.
        New callers should provide ``video_provider_domain``.
        """
        if medical is True:
            video_provider_domain = "medical"
        video_provider_domain = str(video_provider_domain or "general").lower()
        if video_provider_domain not in {"medical", "science", "general"}:
            video_provider_domain = "general"
        requests: List[ProviderRequest] = []

        for strategy in search_plan.strategies:
            if video_provider_domain == "medical":
                # Medical source policy is provider-only; retain the strategy's
                # asset type and modality so modality selection is unchanged.
                compatible = [
                    (cap, cap.modality_affinity.get(strategy.modality_hint, 0.0))
                    for cap in self.capabilities
                    if cap.name == "wikimedia"
                    and (
                        strategy.expected_asset_type == "any"
                        or strategy.expected_asset_type in cap.asset_types
                    )
                ]
            elif video_provider_domain == "science":
                compatible = self._compatible_providers(strategy)
                # Science keeps Wikimedia mandatory where the requested asset
                # type is supported, even if modality affinity is zero.
                wikimedia = next(
                    (cap for cap in self.capabilities
                     if cap.name == "wikimedia"
                     and (strategy.expected_asset_type == "any"
                          or strategy.expected_asset_type in cap.asset_types)),
                    None,
                )
                if wikimedia is not None and all(cap.name != "wikimedia" for cap, _ in compatible):
                    compatible.append((wikimedia, 0.0))
                compatible.sort(key=lambda item: (item[0].name != "wikimedia", -item[1]))
                compatible = compatible[:_MAX_PROVIDERS_PER_STRATEGY]
            else:
                compatible = self._compatible_providers(strategy)
                # Wikimedia remains eligible for genuinely general content,
                # even when the requested modality has no declared affinity.
                wikimedia = next(
                    (cap for cap in self.capabilities
                     if cap.name == "wikimedia"
                     and (strategy.expected_asset_type == "any"
                          or strategy.expected_asset_type in cap.asset_types)),
                    None,
                )
                if wikimedia is not None and all(cap.name != "wikimedia" for cap, _ in compatible):
                    if len(compatible) >= _MAX_PROVIDERS_PER_STRATEGY:
                        compatible[-1] = (wikimedia, 0.0)
                    else:
                        compatible.append((wikimedia, 0.0))
            if not compatible:
                # No provider can serve this strategy — skip it. Do NOT
                # invent a new strategy here; that is FailureRecovery's job.
                continue

            for rank, (cap, score) in enumerate(compatible):
                requests.append(ProviderRequest(
                    provider=cap.name,
                    query=self._format_query(strategy),
                    asset_type=strategy.expected_asset_type,
                    modality=strategy.modality_hint,
                    priority=(strategy.priority * 10) + rank,  # strategy order first, provider rank breaks ties
                    expected_result_count=min(10, cap.max_recommended_per_request),
                    options={"negative_terms": list(strategy.negative_terms)},
                ))

        requests.sort(key=lambda r: r.priority)
        return ProviderRequestCollection(
            requests=requests,
            metadata={
                "strategy_count": len(search_plan.strategies),
                "request_count": len(requests),
                "preferred_modalities": list(search_plan.preferred_modalities),
                "medical": video_provider_domain == "medical",
                "video_provider_domain": video_provider_domain,
            },
        )

    def assert_fetcher_coverage(self, fetchers: Dict[str, object]) -> None:
        """Ensure every routable capability has an execution adapter."""
        missing = sorted({cap.name for cap in self.capabilities if cap.name not in fetchers})
        if missing:
            raise RuntimeError(
                "ProviderRouter capabilities missing CandidateCollector fetchers: "
                + ", ".join(missing)
            )

    def _compatible_providers(self, strategy: SearchStrategy) -> List[Tuple[ProviderCapability, float]]:
        scored = []
        for cap in self.capabilities:
            if strategy.expected_asset_type != "any" and strategy.expected_asset_type not in cap.asset_types:
                continue
            score = cap.modality_affinity.get(strategy.modality_hint, 0.0)
            if score <= 0.0:
                continue
            scored.append((cap, score))
        scored.sort(key=lambda t: -t[1])  # capability-driven order, never list order
        return scored[:_MAX_PROVIDERS_PER_STRATEGY]

    def _format_query(self, strategy: SearchStrategy) -> str:
        # Provider-agnostic phrase selection only. Provider-specific syntax
        # (Pixabay params, Wikimedia search formatting, etc.) is added later
        # by each provider adapter, never here.
        return strategy.phrases[0] if strategy.phrases else ""
