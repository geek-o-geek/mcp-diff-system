"""GitHub client tests.

These use httpx.MockTransport rather than hitting the real API, so CI stays
deterministic and doesn't burn rate limit. The header assertions matter: the
diff media type going in Accept (not a query param) is exactly the kind of
thing that silently returns JSON instead of a diff if you get it wrong.
"""

from __future__ import annotations

import httpx
import pytest

from src.api.clients.github_client import (
    DIFF_MEDIA_TYPE,
    GitHubClient,
    GitHubError,
    GitHubNotFoundError,
    GitHubRateLimitError,
)

SAMPLE_DIFF = """diff --git a/app.py b/app.py
index 1111111..2222222 100644
--- a/app.py
+++ b/app.py
@@ -1,3 +1,4 @@
 def handler():
+    log.info("called")
     return 200
"""


def _client(handler) -> GitHubClient:
    transport = httpx.MockTransport(handler)
    http = httpx.AsyncClient(transport=transport, base_url="https://api.github.com")
    return GitHubClient(client=http)


async def test_get_diff_returns_parsed_diff():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repos/octocat/Hello-World/compare/main...feature"
        return httpx.Response(200, text=SAMPLE_DIFF)

    diff = await _client(handler).get_diff("octocat/Hello-World", "main", "feature")

    assert diff.repo == "octocat/Hello-World"
    assert "def handler():" in diff.content
    assert diff.line_count == 8
    assert diff.truncated is False


async def test_diff_media_type_is_sent_in_accept_header():
    """The media type belongs in Accept. Sent as a query param instead, GitHub
    quietly hands back JSON and the whole pipeline downstream gets garbage."""
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(request.headers)
        return httpx.Response(200, text=SAMPLE_DIFF)

    await _client(handler).get_diff("octocat/Hello-World", "main", "feature")

    assert seen["accept"] == DIFF_MEDIA_TYPE


async def test_rate_limit_detected_from_403_plus_header():
    """GitHub signals exhaustion with 403 + x-ratelimit-remaining: 0, NOT a 429.
    Treating it as a generic 403 would surface a misleading 'forbidden' error."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            json={"message": "API rate limit exceeded"},
            headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1784025263"},
        )

    with pytest.raises(GitHubRateLimitError) as exc:
        await _client(handler).get_diff("octocat/Hello-World", "main", "feature")

    assert exc.value.reset_at == 1784025263


async def test_genuine_403_is_not_mistaken_for_rate_limit():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            json={"message": "Resource not accessible"},
            headers={"x-ratelimit-remaining": "58"},
        )

    with pytest.raises(GitHubError) as exc:
        await _client(handler).get_diff("octocat/Hello-World", "main", "feature")

    assert not isinstance(exc.value, GitHubRateLimitError)


async def test_404_raises_not_found():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"message": "Not Found"})

    with pytest.raises(GitHubNotFoundError):
        await _client(handler).get_diff("octocat/nope", "main", "feature")


async def test_oversized_diff_is_truncated(monkeypatch):
    from src.common.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("MCP_MAX_DIFF_CHARS", "50")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="x" * 500)

    diff = await _client(handler).get_diff("octocat/Hello-World", "main", "feature")

    assert diff.truncated is True
    assert len(diff.content) == 50
    get_settings.cache_clear()
