from types import SimpleNamespace

import pytest

from john_video_package.services.pipeline.asset_selector import AssetSelector
from john_video_package.services.pipeline.intelligent_orchestrator import (
    EnhancedSimplifiedVideoOrchestrator,
)
from john_video_package.services.pipeline.provider_router import (
    ProviderRouter,
    SearchPlan,
    SearchStrategy,
)


def _plan(asset_type="image", modality="live_footage"):
    return SearchPlan(
        strategies=[SearchStrategy("visual", ["test query"], modality, asset_type)]
    )


def _orchestrator():
    obj = EnhancedSimplifiedVideoOrchestrator.__new__(EnhancedSimplifiedVideoOrchestrator)
    obj.asset_selector = SimpleNamespace(
        _MEDICAL_TOPIC_KEYWORDS=[], _NON_MEDICAL_TOPIC_KEYWORDS=[]
    )
    obj._ontology_medical_keywords = lambda: ["hypothalamus", "temperature regulation"]
    obj.science_keywords = {"biology": ["cell", "dna"]}
    obj._asset_use_counts = {}
    obj.used_asset_ids = set()
    obj._session_used_assets = set()
    obj._recent_asset_ids = []
    obj._path_to_source_provider = {}
    obj.MAX_TOTAL_USES_PER_RENDER = 2
    return obj


def test_video_topic_medical_does_not_downgrade_general_looking_scene():
    obj = _orchestrator()
    domain = obj._classify_video_provider_domain(
        "How Your Body Keeps Its Temperature Stable",
        "People walk outside, while the hypothalamus regulates temperature.",
        {},
    )
    assert domain == "medical"


def test_router_medical_is_wikimedia_only_for_image_and_video():
    router = ProviderRouter()
    for asset_type, modality in (("image", "live_footage"), ("video", "live_footage")):
        routed = router.route(_plan(asset_type, modality), video_provider_domain="medical")
        assert routed.requests
        assert {request.provider for request in routed.requests} == {"wikimedia"}


def test_router_science_prioritizes_wikimedia_and_general_keeps_it_eligible():
    router = ProviderRouter()
    science = router.route(_plan(), video_provider_domain="science")
    general = router.route(_plan(), video_provider_domain="general")
    assert science.requests[0].provider == "wikimedia"
    assert "wikimedia" in {request.provider for request in general.requests}
    assert {request.provider for request in general.requests} & {"pexels", "pixabay", "unsplash"}


def test_asset_selector_medical_cannot_be_bypassed_by_allowed_sources():
    selector = AssetSelector({})
    assert selector._select_sources(
        "people walking outside", domain="general", scene_provider_domain="medical"
    ) == ["wikimedia"]


def test_medical_candidate_eligibility_rejects_non_wikimedia():
    obj = _orchestrator()
    obj._video_provider_domain = "medical"
    assert obj._is_asset_eligible_for_current_video({"source": "wikimedia", "url": "w"})
    assert not obj._is_asset_eligible_for_current_video({"source": "pexels", "url": "p"})


def test_final_provenance_gate_rejects_unknown_and_stock_visuals():
    obj = _orchestrator()
    obj._video_provider_domain = "medical"
    with pytest.raises(RuntimeError):
        obj._assert_final_visual_provenance({"file_path": "/tmp/unknown.mp4"}, 0)
    with pytest.raises(RuntimeError):
        obj._assert_final_visual_provenance({"provider": "pixabay"}, 0)
    obj._assert_final_visual_provenance({"provider": "wikimedia"}, 0)
