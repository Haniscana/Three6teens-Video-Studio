import asyncio
from types import SimpleNamespace

from john_video_package.services.pipeline.asset_selector import (
    AssetSelector,
    _compact_narrative_query,
)
from john_video_package.services.pipeline.intelligent_orchestrator import (
    EnhancedSimplifiedVideoOrchestrator,
)
from john_video_package.services.pipeline.scene_director import IntentRefiner


def _orchestrator():
    return EnhancedSimplifiedVideoOrchestrator.__new__(
        EnhancedSimplifiedVideoOrchestrator
    )


def _direction(concept, modality="diagram"):
    return SimpleNamespace(
        primary_concept=concept,
        supporting_concepts=["human physiology"],
        teaching_objective="Explain the body's temperature control",
        educational_intent="Explain human homeostasis",
        visual_modality=modality,
    )


def test_explicit_hypothalamus_target_is_preserved():
    refiner = IntentRefiner()
    intent = refiner.refine(
        "The hypothalamus regulates body temperature.",
        "How the hypothalamus regulates body temperature",
    )
    assert intent["subject"] == "hypothalamus"
    assert intent["system"] == "endocrine"

    enriched = _orchestrator()._enrich_thermoregulation_intent(
        intent,
        _direction("Thermostat and thermoregulation in the human body"),
        scene_text=intent["raw_text"],
        topic=intent["topic"],
    )

    assert enriched["subject"] == "hypothalamus"
    assert enriched["system"] == "endocrine"
    assert enriched["modality"] == "diagram"
    assert "thermoregulation" in enriched["required_terms"]
    assert enriched["confidence"] >= 0.75


def test_generic_thermoregulation_preserves_broader_intent_without_target():
    obj = _orchestrator()
    intent = {
        "subject": None,
        "system": "unknown",
        "modality": "general",
        "required_terms": [],
        "context_terms": [],
        "confidence": 0.5,
    }
    result = obj._enrich_thermoregulation_intent(
        intent,
        _direction("Human thermoregulation and homeostasis"),
        scene_text="Your body maintains a stable internal temperature through thermoregulation.",
        topic="How the body keeps its internal temperature stable",
    )
    assert result["subject"] is None
    assert result["system"] == "unknown"
    assert "thermoregulation" in result["required_terms"]
    assert "temperature regulation" in result["required_terms"]


def test_sweating_scene_does_not_manufacture_hypothalamus():
    obj = _orchestrator()
    intent = {
        "subject": None,
        "system": "unknown",
        "modality": "general",
        "required_terms": [],
        "context_terms": [],
        "confidence": 0.5,
    }
    result = obj._enrich_thermoregulation_intent(
        intent,
        SimpleNamespace(
            primary_concept="Sweating and skin heat release",
            supporting_concepts=["human physiology"],
            teaching_objective="Explain heat release through the skin",
            educational_intent="Explain sweating",
            visual_modality="diagram",
        ),
        scene_text="Sweating helps release excess heat through the skin.",
        topic="How the body cools itself",
    )
    assert result["subject"] is None


def test_unresolved_intent_never_becomes_unknown_anchor_or_query_term():
    obj = _orchestrator()
    intent = {"subject": None, "system": "unknown"}

    assert obj._scene_search_anchor(intent) == ""
    query = _compact_narrative_query(
        "Body temperature regulation Heat", anchor_term=obj._scene_search_anchor(intent)
    )
    assert "unknown" not in query.lower().split()


def test_all_supported_sentinel_values_are_absent_anchors():
    obj = _orchestrator()
    for sentinel in ("unknown", "none", "null", "n/a", "na", "generic", "unspecified"):
        assert obj._scene_search_anchor({"subject": sentinel, "system": sentinel}) == ""


def test_unrelated_temperature_scene_is_not_thermoregulation():
    obj = _orchestrator()
    intent = {
        "subject": None,
        "system": "unknown",
        "modality": "general",
        "required_terms": [],
        "context_terms": [],
        "confidence": 0.5,
    }
    result = obj._enrich_thermoregulation_intent(
        intent,
        SimpleNamespace(
            primary_concept="Room thermostat controls indoor temperature",
            supporting_concepts=[],
            teaching_objective="Control home energy use",
            educational_intent="Explain room climate control",
            visual_modality="live_footage",
        ),
        scene_text="A thermostat controls room temperature.",
        topic="How to reduce home energy use",
    )
    assert result["system"] == "unknown"
    assert result["subject"] is None
    assert result["modality"] == "general"


def test_existing_kidney_and_hypothalamus_intents_remain_intact():
    refiner = IntentRefiner()
    kidney = refiner.refine(
        "The kidney filters blood through the glomerulus.",
        "Blood filtration in kidneys",
    )
    hypothalamus = refiner.refine(
        "The hypothalamus regulates body temperature.",
        "How the hypothalamus regulates body temperature",
    )

    assert kidney["subject"] == "kidney"
    assert kidney["system"] == "urinary"
    assert hypothalamus["subject"] == "hypothalamus"
    assert hypothalamus["system"] == "endocrine"


def test_mocked_asset_selector_boundary_receives_only_verified_anchor():
    async def exercise():
        selector = AssetSelector({})
        captured = []

        async def fake_wikimedia_images(query, anchor_term=None):
            captured.append((query, anchor_term))
            return []

        selector._fetch_wikimedia_images = fake_wikimedia_images
        obj = _orchestrator()

        explicit = IntentRefiner().refine(
            "The hypothalamus regulates body temperature.",
            "How the hypothalamus regulates body temperature",
        )
        explicit = obj._enrich_thermoregulation_intent(
            explicit,
            _direction("Hypothalamus thermoregulation"),
            scene_text=explicit["raw_text"],
            topic=explicit["topic"],
        )
        await selector._fetch_all_images(
            "body temperature regulation Heat",
            domain="medical",
            medical=True,
            anchor_term=obj._scene_search_anchor(explicit),
        )

        unresolved = {
            "subject": None,
            "system": "unknown",
            "modality": "general",
            "required_terms": ["thermoregulation"],
        }
        await selector._fetch_all_images(
            "body temperature regulation Heat",
            domain="medical",
            medical=True,
            anchor_term=obj._scene_search_anchor(unresolved),
        )
        return captured

    captured = asyncio.run(exercise())
    assert captured[0][1] == "hypothalamus"
    assert captured[1][1] == ""
    assert all("unknown" not in query.lower().split() for query, _ in captured)


def test_modular_authoritative_queries_thermoregulation_boundary():
    from unittest.mock import AsyncMock, MagicMock

    class Intercept(Exception):
        def __init__(self, queries):
            self.queries = queries

    def _setup_orch(plan_phrases, direction_intent):
        orch = _orchestrator()
        orch.asset_selector = SimpleNamespace(_MEDICAL_TOPIC_KEYWORDS=[], _total_duration=0.0)
        orch.science_keywords = {}
        orch._reset_wikimedia_circuit_for_scene = MagicMock()
        orch._modular_pipeline_enabled = True
        orch.scene_matcher = MagicMock()
        orch.scene_matcher.determine_media_type.return_value = "image"
        orch.visual_engine = MagicMock()
        orch.visual_engine.generate.return_value = {}
        orch.scene_analyzer = MagicMock()
        orch.scene_analyzer.ontology_attention.compute_attention.return_value = {}
        orch.provider_router = MagicMock()

        fake_vplan = SimpleNamespace(
            visual_modality="diagram",
            preferred_media="image",
            genre="science",
            visual_era="modern",
            all_queries_flat=MagicMock(return_value=["legacy_q1", "legacy_q2"]),
        )
        orch.visual_planner = MagicMock()
        orch.visual_planner.plan = AsyncMock(return_value=fake_vplan)

        strat = SimpleNamespace(
            phrases=list(plan_phrases),
            priority=1,
            expected_asset_type="image",
        )
        orch.query_synthesizer = MagicMock()
        orch.query_synthesizer.synthesize.return_value = SimpleNamespace(strategies=[strat])

        direction = SimpleNamespace(
            primary_concept="Thermoregulation",
            supporting_concepts=[],
            teaching_objective="Explain temperature regulation",
            educational_intent="homeostasis",
            visual_modality="diagram",
            ontology_intent=dict(direction_intent),
        )
        orch.scene_director = MagicMock()
        orch.scene_director.direct = AsyncMock(return_value=direction)

        def mock_guardrails(queries, scene_text):
            raise Intercept(queries)

        orch._apply_topic_guardrails = mock_guardrails
        return orch

    # 1. Supplements are appended for enriched generic thermoregulation intent
    # 2. Planner queries remain first
    # 4. "unknown" is not introduced
    generic_intent = {
        "subject": None,
        "system": "unknown",
        "modality": "general",
        "required_terms": ["thermoregulation", "temperature regulation", "body temperature", "homeostasis"],
        "context_terms": ["thermoregulation", "temperature regulation", "body temperature", "homeostasis"],
        "confidence": 0.8,
    }
    planner_8 = [f"planner_query_{i}" for i in range(8)]
    orch = _setup_orch(planner_8, generic_intent)
    try:
        asyncio.run(orch.get_visual_for_scene({"text": "body temperature regulation"}, "topic", 0))
    except Intercept as e:
        queries = e.queries

    assert not orch.visual_planner.plan.called, "Modular branch should have been taken"
    assert "thermoregulation body temperature homeostasis" in queries
    assert "temperature regulation thermoregulation" in queries
    assert queries[:8] == planner_8
    assert queries[8:] == [
        "thermoregulation body temperature homeostasis",
        "temperature regulation thermoregulation",
    ]
    assert all("unknown" not in q.lower().split() for q in queries)

    # 3. Duplicates are not introduced if supplement already present in planner
    planner_with_dup = [f"planner_query_{i}" for i in range(7)] + ["temperature regulation thermoregulation"]
    orch_dup = _setup_orch(planner_with_dup, generic_intent)
    try:
        asyncio.run(orch_dup.get_visual_for_scene({"text": "body temperature regulation"}, "topic", 0))
    except Intercept as e:
        queries_dup = e.queries

    assert queries_dup.count("temperature regulation thermoregulation") == 1
    assert len(queries_dup) == len(set(queries_dup))

    # 5. Explicit hypothalamus intent remains unchanged
    refiner = IntentRefiner()
    explicit_raw = refiner.refine(
        "The hypothalamus regulates body temperature.",
        "How the hypothalamus regulates body temperature",
    )
    explicit_intent = _orchestrator()._enrich_thermoregulation_intent(
        explicit_raw,
        SimpleNamespace(
            primary_concept="Hypothalamus thermoregulation",
            supporting_concepts=[],
            teaching_objective="Explain temperature regulation",
            educational_intent="homeostasis",
            visual_modality="diagram",
        ),
        scene_text=explicit_raw["raw_text"],
        topic=explicit_raw["topic"],
    )
    assert explicit_intent["subject"] == "hypothalamus"
    assert explicit_intent["system"] == "endocrine"

    hypo_planner = ["hypothalamus"] + [f"hypothalamus_query_{i}" for i in range(7)]
    orch_hypo = _setup_orch(hypo_planner, explicit_intent)
    try:
        asyncio.run(orch_hypo.get_visual_for_scene({"text": "The hypothalamus regulates body temperature."}, "topic", 0))
    except Intercept as e:
        queries_hypo = e.queries

    assert explicit_intent["subject"] == "hypothalamus"
    assert explicit_intent["system"] == "endocrine"
    assert queries_hypo[:8] == hypo_planner

    # 6. A 6-7 original-query case still takes the same branch as before (fallback/plan)
    for count in (6, 7):
        planner = [f"planner_query_{i}" for i in range(count)]
        orch_short = _setup_orch(planner, generic_intent)
        try:
            asyncio.run(orch_short.get_visual_for_scene({"text": "body temperature regulation"}, "topic", 0))
        except Intercept:
            pass
        assert orch_short.visual_planner.plan.called, (
            f"{count} queries with generic thermoregulation must still take the fallback/planner branch"
        )
