import asyncio
from types import SimpleNamespace

from john_video_package.services.pipeline.intelligent_orchestrator import (
    EnhancedSimplifiedVideoOrchestrator,
)


def _candidate(asset_id, url=None):
    return {
        "asset_id": asset_id,
        "url": url or f"https://example.test/{asset_id}.jpg",
        "canonical_url": url or f"https://example.test/{asset_id}.jpg",
        "source": "offline",
        "type": "image",
    }


def _orchestrator():
    obj = EnhancedSimplifiedVideoOrchestrator.__new__(
        EnhancedSimplifiedVideoOrchestrator
    )
    obj.asset_selector = SimpleNamespace(_canonical_url=lambda value: value.split("?", 1)[0])
    obj._asset_use_counts = {}
    obj.used_asset_ids = set()
    obj._session_used_assets = set()
    obj._recent_asset_ids = []
    obj._GLOBAL_RECENT_WINDOW = 12
    obj._asset_history = SimpleNamespace(record_use=lambda _asset_id: None)
    obj._video_usage_count = {}
    obj.scene_analyzer = SimpleNamespace(
        scoring_engine=SimpleNamespace(_mark_asset_used=lambda _asset: None)
    )
    return obj


def _run_recovery(
    candidates,
    outcomes,
    attempted_first=True,
    known_unusable=None,
    failure_reasons=None,
):
    obj = _orchestrator()
    attempted = obj._current_usage_keys(candidates[0]) if attempted_first else set()
    calls = []
    if attempted_first:
        calls.append(candidates[0]["asset_id"])

    async def materialize(candidate):
        calls.append(candidate["asset_id"])
        outcome = outcomes.get(candidate["asset_id"])
        if outcome:
            return candidate, None
        reason = (failure_reasons or {}).get(
            candidate["asset_id"], "synthetic_failure"
        )
        return None, reason

    result = asyncio.run(obj._recover_ranked_visual_candidates(
        scene_index=8,
        ranked_candidates=candidates,
        attempted_keys=attempted,
        materialize_candidate=materialize,
        known_unusable=known_unusable,
    ))
    return obj, calls, result


def test_winner_succeeds_without_recovery_attempts():
    candidate1 = _candidate("candidate1")
    calls = []

    async def materialize(candidate):
        calls.append(candidate["asset_id"])
        return candidate, None

    obj = _orchestrator()
    result = asyncio.run(materialize(candidate1))
    assert result[0] is candidate1
    assert calls == ["candidate1"]
    assert obj._asset_use_counts == {}


def test_winner_fails_second_succeeds():
    candidates = [_candidate("candidate1"), _candidate("candidate2")]
    _, calls, result = _run_recovery(candidates, {"candidate2": True})
    assert calls == ["candidate1", "candidate2"]
    assert result["asset_id"] == "candidate2"


def test_winner_429_second_candidate_succeeds():
    candidates = [_candidate("candidate1"), _candidate("candidate2")]
    _, calls, result = _run_recovery(
        candidates,
        {"candidate2": True},
        failure_reasons={"candidate1": "http_429"},
    )
    assert calls == ["candidate1", "candidate2"]
    assert result["asset_id"] == "candidate2"


def test_first_two_fail_third_succeeds():
    candidates = [_candidate("candidate1"), _candidate("candidate2"), _candidate("candidate3")]
    _, calls, result = _run_recovery(candidates, {"candidate3": True})
    assert calls == ["candidate1", "candidate2", "candidate3"]
    assert result["asset_id"] == "candidate3"


def test_recovery_continues_beyond_two_candidates_until_success():
    candidates = [
        _candidate("candidate1"),
        _candidate("candidate2"),
        _candidate("candidate3"),
        _candidate("candidate4"),
    ]
    _, calls, result = _run_recovery(
        candidates,
        {"candidate4": True},
        failure_reasons={
            "candidate1": "http_429",
            "candidate2": "download_failed",
            "candidate3": "processing_failed",
        },
    )
    assert calls == ["candidate1", "candidate2", "candidate3", "candidate4"]
    assert result["asset_id"] == "candidate4"


def test_multiple_429_candidates_do_not_poison_recovery():
    candidates = [_candidate("candidate1"), _candidate("candidate2"), _candidate("candidate3")]
    _, calls, result = _run_recovery(
        candidates,
        {"candidate3": True},
        failure_reasons={"candidate1": "http_429", "candidate2": "http_429"},
    )
    assert calls == ["candidate1", "candidate2", "candidate3"]
    assert result["asset_id"] == "candidate3"


def test_open_wikimedia_circuit_does_not_suppress_ranked_recovery_pool():
    candidates = [_candidate("candidate1"), _candidate("candidate2")]
    obj = _orchestrator()
    obj._wikimedia_circuit_open = True
    obj._wikimedia_429_streak = 3
    attempted = obj._current_usage_keys(candidates[0])
    calls = []

    async def materialize(candidate):
        calls.append(candidate["asset_id"])
        return candidate, None

    result = asyncio.run(obj._recover_ranked_visual_candidates(
        scene_index=8,
        ranked_candidates=candidates,
        attempted_keys=attempted,
        materialize_candidate=materialize,
    ))
    assert calls == ["candidate2"]
    assert result["asset_id"] == "candidate2"


def test_duplicate_candidates_do_not_count_as_recovery_attempts():
    asset_a = _candidate("asset-a", "https://example.test/a.jpg")
    duplicate_a = _candidate("alias-a", "https://example.test/a.jpg")
    asset_b = _candidate("asset-b")
    asset_c = _candidate("asset-c")
    _, calls, result = _run_recovery(
        [asset_a, duplicate_a, asset_b, asset_c],
        {"asset-b": False, "asset-c": True},
    )
    assert calls == ["asset-a", "asset-b", "asset-c"]
    assert result["asset_id"] == "asset-c"


def test_insufficient_candidates_go_to_existing_fallback_boundary():
    candidates = [_candidate("candidate1"), _candidate("candidate2")]
    _, calls, result = _run_recovery(candidates, {})
    assert calls == ["candidate1", "candidate2"]
    assert result is None


def test_ineligible_candidate_does_not_count_as_attempt():
    candidates = [_candidate("candidate1"), _candidate("candidate2"), _candidate("candidate3")]

    def known_unusable(candidate):
        return candidate["asset_id"] == "candidate2"

    _, calls, result = _run_recovery(
        candidates,
        {"candidate3": True},
        known_unusable=known_unusable,
    )
    assert calls == ["candidate1", "candidate3"]
    assert result["asset_id"] == "candidate3"


def test_recovery_candidate_commits_normally_and_failed_winner_is_not_committed():
    candidates = [_candidate("candidate1"), _candidate("candidate2")]
    obj = _orchestrator()
    attempted = obj._current_usage_keys(candidates[0])
    calls = []

    async def materialize(candidate):
        calls.append(candidate["asset_id"])
        if candidate["asset_id"] == "candidate1":
            return None, "synthetic_failure"
        assert obj._record_successful_asset_use(candidate) is True
        return candidate, None

    result = asyncio.run(obj._recover_ranked_visual_candidates(
        scene_index=8,
        ranked_candidates=candidates,
        attempted_keys=attempted,
        materialize_candidate=materialize,
    ))
    assert calls == ["candidate2"]
    assert result["asset_id"] == "candidate2"
    assert obj._current_asset_usage_count(candidates[1]) == 1
    assert obj._current_asset_usage_count(candidates[0]) == 0
