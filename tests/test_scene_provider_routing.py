from types import SimpleNamespace

from john_video_package.services.pipeline.asset_selector import AssetSelector
from john_video_package.services.pipeline.intelligent_orchestrator import (
    EnhancedSimplifiedVideoOrchestrator,
)


def _orchestrator():
    obj = EnhancedSimplifiedVideoOrchestrator.__new__(
        EnhancedSimplifiedVideoOrchestrator
    )
    obj.asset_selector = SimpleNamespace()
    obj.science_keywords = {
        "biology": ["biology", "cell", "dna", "gene"],
        "physics": ["physics", "quantum", "atom"],
        "space": ["space", "galaxy", "universe"],
    }
    return obj


def test_medical_topic_does_not_classify_general_scene_as_medical():
    obj = _orchestrator()
    topic = "How the hypothalamus regulates body temperature"
    scene = "people walking through bustling city streets"

    assert topic
    assert obj._is_medical_scene(scene) is False
    assert obj._detect_domain("", scene) == "general"


def test_scene_level_medical_content_remains_medical():
    obj = _orchestrator()
    topic = "How the hypothalamus regulates body temperature"
    scene = "The hypothalamus detects changes in body temperature."

    assert topic
    assert obj._is_medical_scene(scene) is True
    assert obj._detect_domain("", scene) == "medical"
    assert obj._is_medical_scene("the glomerulus filters blood") is True
    assert obj._detect_domain("", "the glomerulus filters blood") == "medical"


def test_general_image_or_diagram_intent_is_not_wikimedia_only():
    obj = _orchestrator()
    direction = SimpleNamespace(visual_modality="diagram")
    scene = "a diagram of people walking through a bustling city"

    assert obj._scene_supports_structural_wikimedia(
        scene, medical_scene=False, direction=direction
    ) is False


def test_medical_structural_intent_retains_wikimedia_policy():
    obj = _orchestrator()
    direction = SimpleNamespace(visual_modality="diagram")

    assert obj._scene_supports_structural_wikimedia(
        "the glomerulus filters blood", medical_scene=True, direction=direction
    ) is True


def test_general_provider_registry_is_not_wikimedia_exclusive():
    selector = AssetSelector({})
    sources = selector._select_sources(
        "people walking through bustling city streets",
        modality="general",
        domain="general",
        operation="image",
        medical=False,
    )

    assert "wikimedia" in sources
    assert set(sources) != {"wikimedia"}
    assert {"pexels", "pixabay", "unsplash"}.intersection(sources)


def test_general_topic_and_scene_keep_wikimedia_and_all_configured_sources():
    selector = AssetSelector({})
    selector._source_success_rate.update({
        "pexels": 1.0,
        "pixabay:image": 1.0,
        "pixabay:video": 1.0,
        "unsplash": 1.0,
        "wikimedia": 1.0,
    })

    sources = selector._select_sources(
        "people crossing a busy downtown intersection",
        modality="general",
        domain="general",
        operation="image",
        medical=False,
    )

    assert set(sources) >= {"wikimedia", "pexels", "pixabay", "unsplash"}


def test_general_diagram_modality_does_not_drop_unsplash():
    selector = AssetSelector({})
    selector._source_success_rate.update({
        "pexels": 1.0,
        "pixabay:image": 1.0,
        "unsplash": 1.0,
        "wikimedia": 1.0,
    })

    sources = selector._select_sources(
        "aerial view of a busy city skyline",
        modality="diagram",
        domain="general",
        operation="image",
        medical=False,
    )

    assert set(sources) >= {"wikimedia", "pexels", "pixabay", "unsplash"}


def test_scene_policy_is_isolated_across_medical_and_general_sequence():
    obj = _orchestrator()
    scenes = [
        "The nephron filters blood.",
        "People walking through a busy city.",
        "A kidney filtration diagram shows the glomerulus.",
        "People jogging through a city park.",
    ]

    assert [obj._is_medical_scene(scene) for scene in scenes] == [
        True, False, True, False
    ]


def test_science_structural_intent_preserves_wikimedia_priority_without_medical_flag():
    obj = _orchestrator()
    direction = SimpleNamespace(visual_modality="microscopy")

    assert obj._is_medical_scene("A microscopic view shows filtration across a membrane.") is False
    assert obj._scene_supports_structural_wikimedia(
        "A microscopic view shows filtration across a membrane.",
        medical_scene=False,
        direction=direction,
    ) is True


def test_general_video_routing_keeps_general_sources_eligible():
    selector = AssetSelector({})
    selector._source_success_rate.update({
        "pexels": 1.0,
        "pixabay:video": 1.0,
        "pixabay:image": 1.0,
        "unsplash": 1.0,
        "wikimedia": 1.0,
    })

    sources = selector._select_sources(
        "people jogging through a city park",
        modality="live_footage",
        domain="general",
        operation="video",
        medical=False,
    )

    assert set(sources) >= {"wikimedia", "pexels", "pixabay", "unsplash"}


def test_medical_provider_registry_remains_wikimedia_only():
    selector = AssetSelector({})

    assert selector._select_sources(
        "the glomerulus filters blood",
        modality="general",
        domain="medical",
        operation="image",
        medical=True,
    ) == ["wikimedia"]


def test_provider_domain_medical_topic_general_scene_is_general():
    obj = _orchestrator()
    selector = AssetSelector({})
    selector._source_success_rate.update({
        "pexels": 1.0, "pixabay:image": 1.0, "unsplash": 1.0, "wikimedia": 1.0,
    })

    assert obj._classify_scene_provider_domain(
        "people walking through bustling city streets"
    ) == "general"
    sources = selector._select_sources(
        "people walking through bustling city streets", domain="general",
        scene_provider_domain="general"
    )
    assert set(sources) >= {"wikimedia", "pexels", "pixabay", "unsplash"}
    assert sources != ["wikimedia"]


def test_provider_domain_genuine_medical_scene_is_wikimedia_only():
    obj = _orchestrator()
    selector = AssetSelector({})
    scene = "The hypothalamus detects changes in body temperature"

    assert obj._classify_scene_provider_domain(scene) == "medical"
    assert selector._select_sources(
        scene, domain="medical", medical=True, scene_provider_domain="medical"
    ) == ["wikimedia"]


def test_provider_domain_science_prioritizes_wikimedia_and_keeps_general_sources():
    obj = _orchestrator()
    selector = AssetSelector({})
    selector._source_success_rate.update({
        "pexels": 1.0, "pixabay:image": 1.0, "unsplash": 1.0, "wikimedia": 1.0,
    })
    scene = "scientists examining cellular processes under a microscope"

    assert obj._classify_scene_provider_domain(scene) == "science"
    sources = selector._select_sources(
        "scientists examining cellular processes", domain="general",
        scene_provider_domain="science"
    )
    assert sources[0] == "wikimedia"
    assert set(sources) >= {"wikimedia", "pexels", "pixabay", "unsplash"}


def test_provider_domain_ordinary_scene_preserves_general_order():
    obj = _orchestrator()
    selector = AssetSelector({})
    selector._source_success_rate.update({
        "pexels": 1.0, "pixabay:image": 1.0, "unsplash": 1.0, "wikimedia": 1.0,
    })
    assert obj._classify_scene_provider_domain("a family having dinner") == "general"
    assert selector._select_sources(
        "a family having dinner", domain="general", scene_provider_domain="general"
    ) == ["unsplash", "pexels", "pixabay", "wikimedia"]


def test_provider_domain_sequence_has_no_cross_scene_leakage():
    obj = _orchestrator()
    scenes = [
        "The hypothalamus detects changes in body temperature",
        "people walking through bustling city streets",
        "scientists examining cellular processes under a microscope",
        "people relaxing in a city park",
    ]
    assert [obj._classify_scene_provider_domain(scene) for scene in scenes] == [
        "medical", "general", "science", "general"
    ]


def test_precision_routes_remain_unchanged_for_anatomy_and_scans():
    selector = AssetSelector({})
    selector._source_success_rate.update({"openi": 1.0})
    assert selector._select_sources(
        "hypothalamus anatomy", modality="diagram", domain="medical", medical=False
    ) == ["wikimedia", "pixabay"]
    assert selector._select_sources(
        "chest x-ray scan", modality="general", domain="medical", medical=False
    ) == ["openi", "pixabay"]
