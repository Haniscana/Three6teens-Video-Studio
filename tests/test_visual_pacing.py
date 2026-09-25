import asyncio
from types import SimpleNamespace

import pytest

from john_video_package.services.pipeline.intelligent_orchestrator import (
    EnhancedSimplifiedVideoOrchestrator,
)
from john_video_package.services.pipeline.visual_intelligence_engine import (
    CandidateScore,
    DimensionScore,
    VisualAssessment,
    VisualCandidate,
)


def _candidate(asset_id, text, media_type="image"):
    return VisualCandidate(
        asset_id=asset_id,
        url=f"https://example.test/{asset_id}",
        provider="offline",
        media_type=media_type,
        tags=text.split(),
        raw={"title": text, "type": media_type},
    )


def _orchestrator(candidates, winner_id, semantic_scores=None):
    semantic_scores = semantic_scores or {}
    assessments = []
    for candidate in candidates:
        score = semantic_scores.get(candidate.asset_id, 0.8)
        assessments.append(
            VisualAssessment(
                candidate=candidate,
                dimension_scores=[DimensionScore("semantic", score)],
                score=CandidateScore(weighted_score=score),
            )
        )
    obj = EnhancedSimplifiedVideoOrchestrator.__new__(EnhancedSimplifiedVideoOrchestrator)
    obj._MULTI_VISUAL_MAX_CLIPS = 4
    obj._last_visual_selection = SimpleNamespace(
        chosen=next(c for c in candidates if c.asset_id == winner_id),
        assessments=assessments,
        ranked=candidates,
    )
    return obj


def _direction(primary, supporting=()):
    return SimpleNamespace(
        primary_concept=primary,
        supporting_concepts=list(supporting),
        preferred_subjects=[],
        ontology_intent={},
    )


def _offline_allocator_orchestrator(tmp_path, media_type, winner_id, candidates):
    obj = _orchestrator(candidates, winner_id)
    obj._path_to_source_url = {}
    obj._asset_use_counts = {}
    obj.used_asset_ids = set()
    obj._session_used_assets = set()
    obj._recent_asset_ids = []
    obj._GLOBAL_RECENT_WINDOW = 12
    obj._video_usage_count = {}
    obj._asset_history = SimpleNamespace(record_use=lambda _asset_id: None)
    obj.scene_analyzer = SimpleNamespace(
        scoring_engine=SimpleNamespace(_mark_asset_used=lambda _asset: None)
    )

    paths = {}
    for candidate in candidates:
        path = tmp_path / f"{candidate.asset_id.replace('/', '_')}.mp4"
        path.write_bytes(b"offline")
        paths[candidate.asset_id] = str(path)
        obj._path_to_source_url[str(path)] = candidate.url

    async def download(**kwargs):
        return paths[next(c.asset_id for c in candidates if c.url == kwargs["url"])]

    obj.asset_selector = SimpleNamespace(
        _get_headers=lambda _source: {},
        _download_with_retry=download,
    )

    async def valid(_path, media_type):
        return media_type in ("image", "video")

    async def process(path, _duration):
        return path

    obj._is_clip_visually_valid = valid
    obj._process_video_asset_precise = process
    obj._convert_image_to_video_with_motion = process
    return obj, paths


def _run_real_allocation(tmp_path, media_type="image", desired_count=2, reused=False):
    winner = _candidate("https://example.test/winner", "winner", media_type)
    first = _candidate("first", "first", media_type)
    candidates = [first, winner]
    if desired_count == 3:
        candidates.append(_candidate("third", "third", media_type))
    obj, paths = _offline_allocator_orchestrator(tmp_path, media_type, winner.asset_id, candidates)
    beat_plan = [
        {"candidate_id": first.asset_id, "weight": 4},
        {"candidate_id": winner.asset_id, "weight": 9},
    ]
    if desired_count == 3:
        beat_plan.append({"candidate_id": "third", "weight": 2})
    winner_visual = {
        "asset_id": winner.asset_id,
        "type": "image_video" if media_type == "image" else "background_video",
        "file_path": paths[winner.asset_id],
        "source": "last_valid_reuse" if reused else "new_selection",
    }
    return obj, asyncio.run(obj._build_additional_scene_visuals(
        0, 13.0, winner_visual, desired_count, beat_plan
    ))


@pytest.mark.parametrize("duration", [3.0, 6.0, 10.0, 20.0])
def test_coherent_scene_stays_one_visual_regardless_of_duration(duration):
    candidate = _candidate("kidney", "kidney anatomy filtration")
    obj = _orchestrator([candidate], "kidney")
    plan = obj._plan_semantic_visual_beats(
        duration,
        {"text": "Filtration occurs in the kidney.", "visual_direction": _direction("kidney")},
        [candidate],
    )
    assert len(plan) == 1


@pytest.mark.parametrize("media_type", ["image", "video"])
def test_two_strong_semantic_beats_allow_split_for_both_modalities(media_type):
    brain = _candidate("brain", "brain automatic processes", media_type)
    hypothalamus = _candidate("hypothalamus", "hypothalamus body temperature", media_type)
    obj = _orchestrator([brain, hypothalamus], "brain")
    plan = obj._plan_semantic_visual_beats(
        3.0,
        {
            "text": "The brain controls automatic processes. The hypothalamus regulates body temperature.",
            "visual_direction": _direction("brain", ["hypothalamus"]),
        },
        [brain, hypothalamus],
    )
    assert [beat["candidate_id"] for beat in plan] == ["brain", "hypothalamus"]


@pytest.mark.parametrize("duration", [3.0, 20.0])
def test_semantic_multi_beat_count_is_not_duration_driven(duration):
    brain = _candidate("brain", "brain automatic processes")
    hypothalamus = _candidate("hypothalamus", "hypothalamus body temperature")
    obj = _orchestrator([brain, hypothalamus], "brain")
    scene = {
        "text": "The brain controls automatic processes. The hypothalamus regulates body temperature.",
        "visual_direction": _direction("brain", ["hypothalamus"]),
    }
    assert len(obj._plan_semantic_visual_beats(duration, scene, [brain, hypothalamus])) == 2


def test_long_coherent_scene_remains_single_visual():
    candidate = _candidate("kidney", "kidney anatomy filtration")
    obj = _orchestrator([candidate], "kidney")
    assert len(obj._plan_semantic_visual_beats(
        20.0,
        {"text": "Filtration occurs in the kidney.", "visual_direction": _direction("kidney")},
        [candidate],
    )) == 1


def test_weak_candidate_and_insufficient_pool_fall_back_to_one_visual():
    winner = _candidate("brain", "brain automatic processes")
    weak = _candidate("hypothalamus", "hypothalamus body temperature")
    obj = _orchestrator([winner, weak], "brain", {"hypothalamus": 0.2})
    scene = {
        "text": "The brain controls automatic processes. The hypothalamus regulates body temperature.",
        "visual_direction": _direction("brain", ["hypothalamus"]),
    }
    assert len(obj._plan_semantic_visual_beats(3.0, scene, [winner, weak])) == 1
    assert len(obj._plan_semantic_visual_beats(20.0, scene, [winner])) == 1


def test_winner_can_map_to_later_beat_and_generic_vocabulary_does_not_split():
    brain = _candidate("brain", "brain controls automatic processes")
    hypothalamus = _candidate("hypothalamus", "hypothalamus regulates body temperature")
    obj = _orchestrator([hypothalamus, brain], "hypothalamus")
    scene = {
        "text": "The brain controls automatic processes. The hypothalamus regulates body temperature.",
        "visual_direction": _direction("brain", ["hypothalamus"]),
    }
    plan = obj._plan_semantic_visual_beats(6.0, scene, [hypothalamus, brain])
    assert plan[0]["candidate_id"] == "brain"
    assert plan[1]["candidate_id"] == "hypothalamus"
    assert obj._winner_beat_weight(plan, "hypothalamus") == plan[1]["weight"]
    assert obj._winner_beat_weight(plan, "missing") is None

    generic = _candidate("generic", "medical controls regulates processes")
    generic_obj = _orchestrator([brain, generic], "brain")
    assert len(generic_obj._plan_semantic_visual_beats(40.0, scene, [brain, generic])) == 1


def test_ontology_equivalent_medical_term_can_match_without_literal_overlap():
    winner = _candidate("brain", "brain anatomy")
    equivalent = _candidate("glomerulus", "glomerulus microscopic structure")
    obj = _orchestrator([winner, equivalent], "brain", {"brain": 0.8, "glomerulus": 0.8})
    plan = obj._plan_semantic_visual_beats(
        6.0,
        {
            "text": "The brain controls automatic processes. The filtration barrier in the nephron uses specialized structures.",
            "visual_direction": _direction("brain", ["nephron"]),
        },
        [winner, equivalent],
    )
    assert len(plan) == 2
    assert plan[1]["candidate_id"] == "glomerulus"


def test_strong_vie_without_literal_anchor_survives_beat_prefilter():
    winner = _candidate("brain", "brain anatomy")
    equivalent = _candidate("glomerulus", "glomerulus microscopic structure")
    obj = _orchestrator([winner, equivalent], "brain", {"brain": 0.8, "glomerulus": 0.8})
    scene = {
        "text": "The brain controls automatic processes. The barrier in the nephron is highly selective.",
        "visual_direction": _direction("brain", ["nephron"]),
    }
    plan = obj._plan_semantic_visual_beats(3.0, scene, [winner, equivalent])
    assert plan[1]["candidate_id"] == "glomerulus"


def test_strong_vie_without_beat_specific_relationship_does_not_create_split():
    winner = _candidate("brain", "brain anatomy")
    unrelated = _candidate("generic", "abstract medical diagram")
    obj = _orchestrator([winner, unrelated], "brain", {"brain": 0.8, "generic": 0.99})
    scene = {
        "text": "The brain controls automatic processes. The nephron filters blood.",
        "visual_direction": _direction("brain", ["nephron"]),
    }
    assert len(obj._plan_semantic_visual_beats(6.0, scene, [winner, unrelated])) == 1


def test_ontology_bridge_allows_nonliteral_candidate_when_scene_vie_is_lower():
    winner = _candidate("brain", "brain anatomy")
    equivalent = _candidate("glomerulus", "glomerulus microscopic structure")
    obj = _orchestrator([winner, equivalent], "brain", {"brain": 0.8, "glomerulus": 0.2})
    scene = {
        "text": "The brain controls automatic processes. The nephron filters blood.",
        "visual_direction": _direction("brain", ["nephron"]),
    }
    plan = obj._plan_semantic_visual_beats(6.0, scene, [winner, equivalent])
    assert plan[1]["candidate_id"] == "glomerulus"


def test_similar_vie_scores_different_beats_split_but_same_beat_score_does_not():
    brain = _candidate("brain", "brain controls processes")
    hypothalamus = _candidate("hypothalamus", "hypothalamus regulates temperature")
    different_obj = _orchestrator([brain, hypothalamus], "brain", {"brain": 0.80, "hypothalamus": 0.81})
    different_scene = {
        "text": "The brain controls automatic processes. The hypothalamus regulates temperature.",
        "visual_direction": _direction("brain", ["hypothalamus"]),
    }
    assert len(different_obj._plan_semantic_visual_beats(6.0, different_scene, [brain, hypothalamus])) == 2

    coherent = _candidate("brain", "brain controls automatic processes")
    stronger_same_beat = _candidate("brain-detail", "brain controls automatic processes anatomy")
    same_obj = _orchestrator([coherent, stronger_same_beat], "brain", {"brain": 0.80, "brain-detail": 0.99})
    same_scene = {
        "text": "The brain controls automatic processes and coordinates body function.",
        "visual_direction": _direction("brain"),
    }
    assert len(same_obj._plan_semantic_visual_beats(6.0, same_scene, [coherent, stronger_same_beat])) == 1


def test_duration_allocator_conserves_exact_total_and_does_not_create_count():
    assert EnhancedSimplifiedVideoOrchestrator._allocate_subclip_durations(20.0, 1) == [20.0]
    durations = EnhancedSimplifiedVideoOrchestrator._allocate_subclip_durations(
        3.0, 2, [4.0, 6.0]
    )
    assert sum(durations) == pytest.approx(3.0)
    assert durations == pytest.approx([1.2, 1.8])


@pytest.mark.parametrize("winner_id", ["brain", "hypothalamus"])
def test_reused_or_new_winner_uses_same_mapped_beat_weight(winner_id):
    plan = [
        {"candidate_id": "brain", "weight": 4},
        {"candidate_id": "hypothalamus", "weight": 9},
    ]
    assert EnhancedSimplifiedVideoOrchestrator._winner_beat_weight(plan, winner_id) == (
        4.0 if winner_id == "brain" else 9.0
    )


@pytest.mark.parametrize("media_type", ["image", "video"])
@pytest.mark.parametrize("reused", [False, True])
def test_real_allocator_uses_later_winner_weight_for_new_and_reused_assets(
    tmp_path, media_type, reused
):
    _, visuals = _run_real_allocation(tmp_path, media_type, desired_count=2, reused=reused)
    assert [visual["duration"] for visual in visuals] == pytest.approx([9.0, 4.0])
    assert sum(visual["duration"] for visual in visuals) == pytest.approx(13.0)


@pytest.mark.parametrize("desired_count", [1, 2, 3])
def test_real_allocator_conserves_duration_for_one_two_and_multiple_visuals(
    tmp_path, desired_count
):
    _, visuals = _run_real_allocation(tmp_path, "image", desired_count=desired_count)
    assert sum(visual["duration"] for visual in visuals) == pytest.approx(13.0)
    assert len(visuals) == desired_count


@pytest.mark.parametrize("failure", ["download", "validation"])
def test_additional_visual_failures_do_not_consume_central_ledger(tmp_path, failure):
    winner = _candidate("https://example.test/winner", "winner", "image")
    second = _candidate("second", "second", "image")
    obj, paths = _offline_allocator_orchestrator(
        tmp_path, "image", winner.asset_id, [second, winner]
    )
    if failure == "download":
        async def failed_download(**_kwargs):
            return None
        obj.asset_selector._download_with_retry = failed_download
    else:
        async def invalid(_path, media_type):
            return False
        obj._is_clip_visually_valid = invalid

    winner_visual = {
        "asset_id": winner.asset_id,
        "type": "image_video",
        "file_path": paths[winner.asset_id],
    }
    visuals = asyncio.run(obj._build_additional_scene_visuals(
        0, 13.0, winner_visual, 2,
        [{"candidate_id": second.asset_id, "weight": 4},
         {"candidate_id": winner.asset_id, "weight": 9}],
    ))
    assert len(visuals) == 1
    assert obj._asset_use_counts == {}


def test_additional_visual_success_commits_exactly_one_central_ledger_use(tmp_path):
    obj, visuals = _run_real_allocation(tmp_path, "image", desired_count=2)
    assert len(visuals) == 2
    second_asset = {"source": "offline", "asset_id": "first", "url": "https://example.test/first", "type": "image"}
    assert obj._current_asset_usage_count(second_asset) == 1


def test_weak_semantic_gain_rejects_tiny_rapid_cut_but_important_short_beat_remains():
    winner = _candidate("brain", "brain controls automatic processes")
    weak = _candidate("hypothalamus", "hypothalamus regulates temperature")
    obj = _orchestrator([winner, weak], "brain", {"brain": 0.8, "hypothalamus": 0.4})
    weak_scene = {
        "text": "The brain controls automatic processes. The hypothalamus regulates temperature.",
        "visual_direction": _direction("brain", ["hypothalamus"]),
    }
    assert len(obj._plan_semantic_visual_beats(0.8, weak_scene, [winner, weak])) == 1

    strong = _candidate("hypothalamus", "hypothalamus regulates temperature")
    important_obj = _orchestrator(
        [winner, strong], "brain", {"brain": 0.8, "hypothalamus": 0.95}
    )
    assert len(important_obj._plan_semantic_visual_beats(
        0.8, weak_scene, [winner, strong]
    )) == 2


def test_max_clip_ceiling_is_only_a_safety_cap():
    concepts = ["brain", "hypothalamus", "pituitary", "thyroid", "adrenal"]
    candidates = [_candidate(c, c) for c in concepts]
    obj = _orchestrator(candidates, "brain")
    scene = {
        "text": ". ".join(f"The {c} matters" for c in concepts) + ".",
        "visual_direction": _direction("brain", concepts[1:]),
    }
    plan = obj._plan_semantic_visual_beats(60.0, scene, candidates)
    assert len(plan) <= 4
    assert obj._plan_multi_visual_split(3.0, scene) == len(plan)


def test_two_use_ledger_remains_enforced():
    obj = EnhancedSimplifiedVideoOrchestrator.__new__(EnhancedSimplifiedVideoOrchestrator)
    obj._asset_use_counts = {}
    asset = {"source": "offline", "id": "asset-1", "url": "https://example.test/asset-1"}
    assert obj._commit_current_asset_use(asset)
    assert obj._commit_current_asset_use(asset)
    assert not obj._is_asset_eligible_for_current_video(asset)
