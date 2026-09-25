import asyncio

from john_video_package.services.pipeline import intelligent_orchestrator as orchestrator_module


class _FakeContent:
    def __init__(self, payload):
        self._payload = payload

    async def iter_chunked(self, _size):
        yield self._payload


class _TimeoutContent:
    async def iter_chunked(self, _size):
        yield b"x" * 12_000
        raise asyncio.TimeoutError()


class _FakeResponse:
    def __init__(self, status, payload=b"", headers=None):
        self.status = status
        self.headers = headers or {}
        self.history = ()
        self.content = _FakeContent(payload)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False


class _TimeoutResponse(_FakeResponse):
    def __init__(self, headers=None):
        super().__init__(200, b"", headers)
        self.content = _TimeoutContent()


class _FakeSession:
    def __init__(self, responses, calls):
        self._responses = responses
        self._calls = calls

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False

    def get(self, url, **_kwargs):
        self._calls[url] = self._calls.get(url, 0) + 1
        return _FakeResponse(*self._responses[url].pop(0))


class _TimeoutSession(_FakeSession):
    def get(self, url, **_kwargs):
        self._calls[url] = self._calls.get(url, 0) + 1
        return _TimeoutResponse({"Content-Length": str(100 * 1024 * 1024)})


class _FakeClock:
    def __init__(self):
        self.value = 0.0
        self.sleeps = []

    async def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.value += seconds


def _install_fake_download_clock(monkeypatch, clock):
    monkeypatch.setattr(orchestrator_module.time, "monotonic", lambda: clock.value)
    monkeypatch.setattr(orchestrator_module.asyncio, "sleep", clock.sleep)


def test_wikimedia_429_retries_are_bounded_and_next_candidate_remains_available(
    monkeypatch, tmp_path
):
    first_url = "https://upload.wikimedia.org/first.jpg"
    second_url = "https://upload.wikimedia.org/second.jpg"
    permanent_url = "https://upload.wikimedia.org/permanent.jpg"
    payload = b"x" * 12_000
    responses = {
        first_url: [(429, b"", {"Retry-After": "0"}), (429, b"", {"Retry-After": "0"})],
        second_url: [(200, payload, {})],
        permanent_url: [(503, b"", {}), (503, b"", {})],
    }
    calls = {}

    def session_factory(*_args, **_kwargs):
        return _FakeSession(responses, calls)

    monkeypatch.setattr(orchestrator_module.aiohttp, "ClientSession", session_factory)

    cache = orchestrator_module.AssetCache()
    cache._workspace_downloads = tmp_path
    cache.set_retry_limit(2)

    first = asyncio.run(cache.download_asset(first_url, "wikimedia", "image"))
    second = asyncio.run(cache.download_asset(second_url, "wikimedia", "image"))
    permanent = asyncio.run(cache.download_asset(permanent_url, "wikimedia", "image"))

    assert first is None
    assert second is not None and second.exists()
    assert permanent is None
    assert calls[first_url] == 2
    assert calls[second_url] == 1
    assert calls[permanent_url] == 2


def test_wikimedia_circuit_failure_state_does_not_cross_scene_boundary():
    obj = orchestrator_module.EnhancedSimplifiedVideoOrchestrator.__new__(
        orchestrator_module.EnhancedSimplifiedVideoOrchestrator
    )
    obj._wikimedia_429_streak = 0
    obj._wikimedia_circuit_open = False
    obj._WIKIMEDIA_CIRCUIT_THRESHOLD = 3
    obj._wikimedia_circuit_opened_at = 0.0
    obj._WIKIMEDIA_CIRCUIT_COOLDOWN_SECONDS = 45.0
    obj._wikimedia_probe_in_flight = False
    obj._wikimedia_circuit_scene_index = None

    for _ in range(3):
        obj._wikimedia_circuit_record_result(
            scene_index=0,
            url="https://upload.wikimedia.org/candidate.jpg",
            success=False,
            was_rate_limited=True,
        )
    assert obj._wikimedia_circuit_open is True

    obj._reset_wikimedia_circuit_for_scene(1)

    assert obj._wikimedia_circuit_open is False
    assert obj._wikimedia_429_streak == 0
    assert obj._wikimedia_circuit_should_bypass() is False


def test_retry_after_ten_is_honored_inside_active_window(monkeypatch, tmp_path):
    url = "https://upload.wikimedia.org/retry-10.jpg"
    responses = {url: [(429, b"", {"Retry-After": "10"}), (200, b"x" * 12_000, {})]}
    calls = {}
    clock = _FakeClock()
    _install_fake_download_clock(monkeypatch, clock)
    monkeypatch.setattr(
        orchestrator_module.aiohttp,
        "ClientSession",
        lambda *_args, **_kwargs: _FakeSession(responses, calls),
    )

    cache = orchestrator_module.AssetCache()
    cache._workspace_downloads = tmp_path
    cache.set_retry_limit(2)
    result = asyncio.run(cache.download_asset(url, "wikimedia", "image"))

    assert result is not None
    assert calls[url] == 2
    assert clock.sleeps == [10]
    assert clock.value == 10


def test_retry_after_sixty_is_bounded_by_remaining_active_window(monkeypatch, tmp_path):
    url = "https://upload.wikimedia.org/retry-60.jpg"
    responses = {url: [(429, b"", {"Retry-After": "60"}), (200, b"x" * 12_000, {})]}
    calls = {}
    clock = _FakeClock()
    _install_fake_download_clock(monkeypatch, clock)
    monkeypatch.setattr(
        orchestrator_module.aiohttp,
        "ClientSession",
        lambda *_args, **_kwargs: _FakeSession(responses, calls),
    )

    cache = orchestrator_module.AssetCache()
    cache._workspace_downloads = tmp_path
    cache.set_retry_limit(2)
    result = asyncio.run(cache.download_asset(url, "wikimedia", "image"))

    assert result is not None
    assert calls[url] == 2
    assert clock.sleeps == [60]
    assert clock.value == 60


def test_retry_after_three_hundred_cannot_block_beyond_ninety_seconds(
    monkeypatch, tmp_path
):
    url = "https://upload.wikimedia.org/retry-300.jpg"
    responses = {
        url: [
            (429, b"", {"Retry-After": "300"}),
            (200, b"x" * 12_000, {}),
        ]
    }
    calls = {}
    clock = _FakeClock()
    _install_fake_download_clock(monkeypatch, clock)
    monkeypatch.setattr(
        orchestrator_module.aiohttp,
        "ClientSession",
        lambda *_args, **_kwargs: _FakeSession(responses, calls),
    )

    cache = orchestrator_module.AssetCache()
    cache._workspace_downloads = tmp_path
    cache.set_retry_limit(2)
    result = asyncio.run(cache.download_asset(url, "wikimedia", "image"))

    assert result is None
    assert calls[url] == 1
    assert clock.sleeps == [90]
    assert clock.value <= 90
    assert cache._url_cooldowns[url] > 0


def test_failed_candidate_cooldown_does_not_delay_next_candidate(monkeypatch, tmp_path):
    first_url = "https://upload.wikimedia.org/cooldown-first.jpg"
    second_url = "https://upload.wikimedia.org/cooldown-second.jpg"
    responses = {
        first_url: [(429, b"", {"Retry-After": "0"})],
        second_url: [(200, b"x" * 12_000, {})],
    }
    calls = {}
    clock = _FakeClock()
    _install_fake_download_clock(monkeypatch, clock)
    monkeypatch.setattr(
        orchestrator_module.aiohttp,
        "ClientSession",
        lambda *_args, **_kwargs: _FakeSession(responses, calls),
    )

    cache = orchestrator_module.AssetCache()
    cache._workspace_downloads = tmp_path
    cache.set_retry_limit(1)
    assert asyncio.run(cache.download_asset(first_url, "wikimedia", "image")) is None
    first_finished_at = clock.value
    assert asyncio.run(cache.download_asset(second_url, "wikimedia", "image")) is not None

    assert first_url in cache._url_cooldowns
    assert calls[second_url] == 1
    assert clock.value == first_finished_at
    assert first_finished_at < 120


def test_consecutive_429_candidates_do_not_add_per_url_cooldown_sleep(
    monkeypatch, tmp_path
):
    urls = [
        "https://upload.wikimedia.org/consecutive-a.jpg",
        "https://upload.wikimedia.org/consecutive-b.jpg",
    ]
    responses = {
        url: [
            (429, b"", {"Retry-After": "300"}),
            (429, b"", {"Retry-After": "300"}),
        ]
        for url in urls
    }
    calls = {}
    clock = _FakeClock()
    _install_fake_download_clock(monkeypatch, clock)
    monkeypatch.setattr(
        orchestrator_module.aiohttp,
        "ClientSession",
        lambda *_args, **_kwargs: _FakeSession(responses, calls),
    )

    cache = orchestrator_module.AssetCache()
    cache._workspace_downloads = tmp_path
    cache.set_retry_limit(2)
    for url in urls:
        assert asyncio.run(cache.download_asset(url, "wikimedia", "image")) is None

    assert clock.value == 180
    assert all(url in cache._url_cooldowns for url in urls)


def test_content_length_gives_large_wikimedia_video_a_bounded_body_deadline(
    monkeypatch, tmp_path
):
    observed = []
    url_sizes = (
        ("https://upload.wikimedia.org/100mb.webm", 100 * 1024 * 1024, 230.0),
        ("https://upload.wikimedia.org/150mb.webm", 150 * 1024 * 1024, 330.0),
        ("https://upload.wikimedia.org/250mb.webm", 250 * 1024 * 1024, 530.0),
    )

    async def capture_wait_for(awaitable, timeout):
        observed.append(timeout)
        return await awaitable

    monkeypatch.setattr(orchestrator_module.asyncio, "wait_for", capture_wait_for)

    for url, size, expected_deadline in url_sizes:
        responses = {
            url: [(200, b"x" * 12_000, {"Content-Length": str(size)})]
        }
        calls = {}
        monkeypatch.setattr(
            orchestrator_module.aiohttp,
            "ClientSession",
            lambda *_args, **_kwargs: _FakeSession(responses, calls),
        )
        cache = orchestrator_module.AssetCache()
        cache._workspace_downloads = tmp_path
        result = asyncio.run(cache.download_asset(url, "wikimedia", "video"))
        assert result is not None
        assert abs(observed[-1] - expected_deadline) < 0.01


def test_large_wikimedia_transfer_uses_progress_deadline_not_old_video_timeout(
    monkeypatch, tmp_path
):
    url = "https://upload.wikimedia.org/progressing-100mb.webm"
    responses = {
        url: [(200, b"x" * 12_000, {"Content-Length": str(100 * 1024 * 1024)})]
    }
    calls = {}
    observed = []

    async def capture_wait_for(awaitable, timeout):
        observed.append(timeout)
        return await awaitable

    monkeypatch.setattr(orchestrator_module.asyncio, "wait_for", capture_wait_for)
    monkeypatch.setattr(
        orchestrator_module.aiohttp,
        "ClientSession",
        lambda *_args, **_kwargs: _FakeSession(responses, calls),
    )

    cache = orchestrator_module.AssetCache()
    cache._workspace_downloads = tmp_path
    result = asyncio.run(cache.download_asset(url, "wikimedia", "video"))

    assert result is not None
    assert abs(observed[0] - 230.0) < 0.01


def test_genuine_large_transfer_timeout_cleans_partial_output(monkeypatch, tmp_path):
    url = "https://upload.wikimedia.org/stalled-100mb.webm"
    calls = {}
    monkeypatch.setattr(
        orchestrator_module.aiohttp,
        "ClientSession",
        lambda *_args, **_kwargs: _TimeoutSession({}, calls),
    )

    cache = orchestrator_module.AssetCache()
    cache._workspace_downloads = tmp_path
    assert asyncio.run(cache.download_asset(url, "wikimedia", "video")) is None
    assert not list(tmp_path.glob("temp_*"))


def test_429_then_large_response_gets_size_aware_body_deadline(monkeypatch, tmp_path):
    url = "https://upload.wikimedia.org/retry-then-100mb.webm"
    responses = {
        url: [
            (429, b"", {"Retry-After": "10"}),
            (200, b"x" * 12_000, {"Content-Length": str(100 * 1024 * 1024)}),
        ]
    }
    calls = {}
    observed = []
    clock = _FakeClock()
    _install_fake_download_clock(monkeypatch, clock)

    async def capture_wait_for(awaitable, timeout):
        observed.append(timeout)
        return await awaitable

    monkeypatch.setattr(orchestrator_module.asyncio, "wait_for", capture_wait_for)
    monkeypatch.setattr(
        orchestrator_module.aiohttp,
        "ClientSession",
        lambda *_args, **_kwargs: _FakeSession(responses, calls),
    )

    cache = orchestrator_module.AssetCache()
    cache._workspace_downloads = tmp_path
    result = asyncio.run(cache.download_asset(url, "wikimedia", "video"))

    assert result is not None
    assert calls[url] == 2
    assert clock.sleeps == [10]
    assert observed == [230.0]


def test_missing_content_length_keeps_safe_ordinary_video_fallback(
    monkeypatch, tmp_path
):
    url = "https://upload.wikimedia.org/unknown-size.webm"
    responses = {url: [(200, b"x" * 12_000, {})]}
    calls = {}
    observed = []

    async def capture_wait_for(awaitable, timeout):
        observed.append(timeout)
        return await awaitable

    monkeypatch.setattr(orchestrator_module.asyncio, "wait_for", capture_wait_for)
    monkeypatch.setattr(
        orchestrator_module.aiohttp,
        "ClientSession",
        lambda *_args, **_kwargs: _FakeSession(responses, calls),
    )

    cache = orchestrator_module.AssetCache()
    cache._workspace_downloads = tmp_path
    assert asyncio.run(cache.download_asset(url, "wikimedia", "video")) is not None
    assert observed == [30]
