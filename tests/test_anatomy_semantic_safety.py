from types import SimpleNamespace

from john_video_package.services.pipeline.intelligent_orchestrator import (
    EnhancedSimplifiedVideoOrchestrator,
)


def _orchestrator():
    return EnhancedSimplifiedVideoOrchestrator.__new__(
        EnhancedSimplifiedVideoOrchestrator
    )


def _eligible(scene, candidate, *, modality=""):
    obj = _orchestrator()
    direction = SimpleNamespace(visual_modality=modality)
    guard = obj._build_anatomy_guard(scene, {}, direction)
    assert guard["active"]
    return obj._anatomy_candidate_is_eligible(candidate, guard)


def _candidate(title, tags=""):
    return {"title": title, "tags": tags}


def test_human_kidney_scene_accepts_relevant_human_anatomy():
    assert _eligible(
        "Human kidneys filter blood",
        _candidate("Human kidney anatomy", "renal nephron"),
    )


def test_human_kidney_scene_rejects_animal_kidney():
    assert not _eligible(
        "Human kidneys filter blood",
        _candidate("Mouse kidney anatomy", "animal renal system"),
    )


def test_hypothalamus_scene_rejects_unrelated_human_kidney():
    assert not _eligible(
        "The hypothalamus regulates body temperature",
        _candidate("Human kidney anatomy", "renal system"),
    )


def test_generic_human_anatomy_does_not_authorize_specific_organ_graphic():
    assert not _eligible(
        "An overview of human anatomy",
        _candidate("Kidney anatomical diagram", "medical illustration"),
    )


def test_relevant_anatomical_diagram_remains_eligible():
    assert _eligible(
        "Nephrons filter blood",
        _candidate("Nephron anatomical diagram", "renal filtration"),
        modality="anatomical_diagram",
    )


def test_unrelated_graphic_is_rejected():
    assert not _eligible(
        "Nephrons filter blood",
        _candidate("Brain anatomical diagram", "nervous system"),
        modality="anatomical_diagram",
    )


def test_generic_medical_lifestyle_candidate_is_rejected_for_anatomy_scene():
    assert not _eligible(
        "The heart pumps blood through the body",
        _candidate("Doctor talking to patient in hospital", "healthcare"),
    )


def test_animal_scene_accepts_relevant_animal_anatomy():
    assert _eligible(
        "Mouse kidneys filter blood",
        _candidate("Mouse kidney anatomy", "animal renal system"),
    )


def test_animal_scene_rejects_human_substitution():
    assert not _eligible(
        "Mouse kidneys filter blood",
        _candidate("Human kidney anatomy", "human renal system"),
    )


def test_generic_human_anatomy_rejects_sensitive_regions():
    scene = "An overview of human anatomy"
    assert not _eligible(scene, _candidate("Penis anatomy medical illustration"))
    assert not _eligible(scene, _candidate("Vulva anatomical diagram"))
    assert not _eligible(scene, _candidate("Rectal anatomy medical illustration"))


def test_unrelated_systems_do_not_authorize_sensitive_regions():
    assert not _eligible(
        "The urinary system removes waste",
        _candidate("Penile anatomy diagram"),
        modality="anatomical_diagram",
    )
    assert not _eligible(
        "The digestive system processes food",
        _candidate("Rectal anatomy diagram"),
        modality="anatomical_diagram",
    )


def test_explicit_sensitive_anatomy_scene_allows_required_region():
    assert _eligible(
        "Penile anatomy and male reproductive physiology",
        _candidate("Penis anatomy medical illustration"),
        modality="anatomical_diagram",
    )
    assert _eligible(
        "Anorectal anatomy and rectal physiology",
        _candidate("Rectal anatomy diagram"),
        modality="anatomical_diagram",
    )
