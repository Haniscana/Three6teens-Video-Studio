from pathlib import Path
from types import SimpleNamespace

from john_video_package.services.pipeline.intelligent_orchestrator import (
    EnhancedSimplifiedVideoOrchestrator,
)


def _asset(asset_id, source="offline"):
    return {
        "asset_id": asset_id,
        "url": f"https://example.test/{asset_id}.mp4",
        "canonical_url": f"https://example.test/{asset_id}.mp4",
        "source": source,
        "type": "video",
    }


def _orchestrator(tmp_path, assets):
    obj = EnhancedSimplifiedVideoOrchestrator.__new__(
        EnhancedSimplifiedVideoOrchestrator
    )
    obj.asset_selector = SimpleNamespace(
        _canonical_url=lambda value: value.split("?", 1)[0]
    )
    obj._asset_use_counts = {}
    obj.used_asset_ids = set()
    obj._session_used_assets = set()
    obj._recent_asset_ids = []
    obj._GLOBAL_RECENT_WINDOW = 12
    obj._video_usage_count = {}
    obj._asset_history = SimpleNamespace(
        record_use=lambda _asset_id: None,
        is_quarantined=lambda _url: False,
    )
    obj.scene_analyzer = SimpleNamespace(
        scoring_engine=SimpleNamespace(_mark_asset_used=lambda _asset: None)
    )
    obj._failed_urls = set()
    obj._failed_image_urls = set()
    obj._image_url_fail_counts = {}
    obj._last_rendered_valid_asset = assets[0]
    obj._last_rendered_valid_path = str(tmp_path / f"{assets[0]['asset_id']}.mp4")
    obj._last_rendered_valid_source = assets[0]["source"]
    obj._consecutive_last_valid_reuse = 0
    obj._MAX_CONSECUTIVE_LAST_VALID_REUSE = 2
    obj._validated_real_clip_history = []
    obj._reuse_history_order = 0
    for asset in assets:
        path = tmp_path / f"{asset['asset_id']}.mp4"
        path.write_bytes(b"validated-real-clip")
        obj._remember_valid_real_clip(asset, str(path))
    return obj


def _reuse(obj, scene_index=1):
    return obj._last_valid_reuse_result(
        scene_index, 2.0,
        medical=getattr(obj, "_video_provider_domain", "general") == "medical",
    )


def test_same_clip_is_allowed_twice_then_rotates_to_alternative(tmp_path):
    assets = [_asset("A"), _asset("B"), _asset("C")]
    obj = _orchestrator(tmp_path, assets)

    assert Path(_reuse(obj)["file_path"]).name == "A.mp4"
    assert Path(_reuse(obj)["file_path"]).name == "A.mp4"
    assert Path(_reuse(obj)["file_path"]).name == "B.mp4"


def test_switched_clip_is_allowed_twice_before_next_switch(tmp_path):
    assets = [_asset("A"), _asset("B"), _asset("C")]
    obj = _orchestrator(tmp_path, assets)

    selected = [Path(_reuse(obj)["file_path"]).stem for _ in range(6)]
    assert selected == ["A", "A", "B", "B", "C", "C"]


def test_invalid_historical_clip_is_excluded(tmp_path):
    assets = [_asset("A"), _asset("B"), _asset("C")]
    obj = _orchestrator(tmp_path, assets)
    obj._failed_urls.add(assets[1]["url"])

    selected = [Path(_reuse(obj)["file_path"]).stem for _ in range(4)]
    assert selected == ["A", "A", "C", "C"]


def test_only_one_valid_historical_clip_remains_functional(tmp_path):
    asset = _asset("A")
    obj = _orchestrator(tmp_path, [asset])

    selected = [Path(_reuse(obj)["file_path"]).stem for _ in range(3)]
    assert selected == ["A", "A", "A"]


def test_normal_candidate_state_is_not_changed_by_reuse_helper(tmp_path):
    asset = _asset("A")
    obj = _orchestrator(tmp_path, [asset])
    before = dict(obj._asset_use_counts)
    result = _reuse(obj)

    assert result["source"] == "last_valid_reuse"
    assert before == {}
    assert obj._last_rendered_valid_asset["asset_id"] == "A"


def _medical_orchestrator(tmp_path, asset):
    obj = _orchestrator(tmp_path, [asset])
    obj._video_provider_domain = "medical"
    return obj


def test_medical_verified_wikimedia_reuse_is_accepted(tmp_path):
    asset = _asset("wm", source="wikimedia")
    obj = _medical_orchestrator(tmp_path, asset)
    visual = _reuse(obj)

    obj._assert_final_visual_provenance(visual, 0)


def test_medical_non_wikimedia_reuse_is_rejected(tmp_path):
    for source in ("pexels", "pixabay"):
        asset = _asset(source, source=source)
        obj = _medical_orchestrator(tmp_path, asset)
        assert _reuse(obj) is None


def test_medical_unknown_reuse_is_rejected(tmp_path):
    asset = _asset("unknown", source="")
    obj = _medical_orchestrator(tmp_path, asset)

    assert _reuse(obj) is None


def test_medical_historical_wikimedia_provenance_is_retained(tmp_path):
    asset = _asset("historical-wm", source="wikimedia")
    obj = _medical_orchestrator(tmp_path, asset)
    visual = _reuse(obj)

    assert visual["provider"] == "wikimedia"
    assert visual["asset_url"] == asset["url"]
    obj._assert_final_visual_provenance(visual, 0)


def test_medical_derived_path_retains_wikimedia_provenance(tmp_path):
    asset = _asset("derived-wm", source="wikimedia")
    obj = _medical_orchestrator(tmp_path, asset)
    source_path = obj._last_rendered_valid_path
    derived_path = str(tmp_path / "derived-wm-processed.mp4")

    obj._propagate_path_provenance(source_path, derived_path, asset=asset)

    assert obj._path_to_source_provider[derived_path] == "wikimedia"
    obj._assert_final_visual_provenance(
        {"type": "reused_clip", "file_path": derived_path}, 0
    )


def test_medical_visual_and_path_provider_conflict_is_rejected(tmp_path):
    asset = _asset("conflict", source="wikimedia")
    obj = _medical_orchestrator(tmp_path, asset)
    path = obj._last_rendered_valid_path
    obj._path_to_source_provider[path] = "wikimedia"

    try:
        obj._assert_final_visual_provenance(
            {"type": "background_video", "file_path": path, "provider": "pexels"}, 0
        )
    except RuntimeError as exc:
        assert "provider=unknown" in str(exc)
    else:
        raise AssertionError("contradictory provenance must be rejected")


def test_visual_semantic_source_labels_never_become_path_provenance(tmp_path):
    obj = _medical_orchestrator(tmp_path, _asset("semantic", source=""))
    source_path = str(tmp_path / "semantic-source.mp4")

    for label in ("last_valid_reuse", "loop_filler", "adaptive_filler_high"):
        derived_path = str(tmp_path / f"{label}.mp4")
        obj._propagate_path_provenance(
            source_path, derived_path, asset={"source": label}
        )
        assert derived_path not in obj._path_to_source_provider


def test_visual_explicit_provider_is_preserved(tmp_path):
    obj = _medical_orchestrator(tmp_path, _asset("explicit", source=""))
    derived_path = str(tmp_path / "explicit-derived.mp4")

    obj._propagate_path_provenance(
        str(tmp_path / "missing-source.mp4"),
        derived_path,
        asset={"provider": "wikimedia", "source": "loop_filler"},
    )

    assert obj._path_to_source_provider[derived_path] == "wikimedia"


def test_unrecognized_provider_value_is_unknown(tmp_path):
    obj = _medical_orchestrator(tmp_path, _asset("unrecognized", source=""))
    derived_path = str(tmp_path / "unrecognized-derived.mp4")

    obj._propagate_path_provenance(
        str(tmp_path / "missing-source.mp4"),
        derived_path,
        asset={"provider": "not_a_provider"},
    )

    assert derived_path not in obj._path_to_source_provider
    assert obj._rendered_visual_provider({
        "file_path": derived_path,
        "provider": "not_a_provider",
    }) == ""


def test_path_provider_remains_authoritative_over_semantic_visual_source(tmp_path):
    obj = _medical_orchestrator(tmp_path, _asset("authoritative", source=""))
    path = str(tmp_path / "authoritative.mp4")
    obj._path_to_source_provider[path] = "wikimedia"

    assert obj._rendered_visual_provider({
        "file_path": path,
        "source": "loop_filler",
    }) == "wikimedia"
