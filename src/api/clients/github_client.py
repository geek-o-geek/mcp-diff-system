"""Async GitHub client. Phase 1 scope: fetch a unified diff, nothing else.

Two things worth knowing about GitHub's diff API, both of which are easy to
get wrong:

1. The diff media type goes in the *Accept* header, not a query parameter.
   `Accept: application/vnd.github.diff` against the compare endpoint returns
   raw unified-diff text rather than JSON.

2. Rate limiting shows up as a 403 (not a 429) with `x-ratelimit-remaining: 0`.
   Keying off that header is more robust than string-matching the body.

Retries, exponential backoff and the circuit breaker land in Phase 4. This
client fails fast and reports clearly; that is the correct amount of machinery
for a walking skeleton.
"""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from src.common.config import get_settings

DIFF_MEDIA_TYPE = "application/vnd.github.diff"


class GitHubError(Exception):
    """Base class for GitHub client failures."""


class GitHubRateLimitError(GitHubError):
    """Rate limit exhausted. `reset_at` is a unix timestamp."""

    def __init__(self, message: str, reset_at: int | None = None):
        super().__init__(message)
        self.reset_at = reset_at


class GitHubNotFoundError(GitHubError):
    """Repo or ref does not exist, or the token cannot see it."""


@dataclass
class Diff:
    repo: str
    base: str
    head: str
    content: str
    line_count: int
    truncated: bool


class GitHubClient:
    def __init__(self, client: httpx.AsyncClient | None = None):
        # Accepting an injected client keeps this testable without patching
        # globals: tests pass an AsyncClient wired to a MockTransport.
        self._settings = get_settings()
        self._client = client

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": DIFF_MEDIA_TYPE,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self._settings.github_token:
            headers["Authorization"] = f"Bearer {self._settings.github_token}"
        return headers

    async def _request(self, path: str) -> httpx.Response:
        if self._client is not None:
            return await self._client.get(path, headers=self._headers())

        async with httpx.AsyncClient(
            base_url=self._settings.github_api_base,
            timeout=self._settings.request_timeout_seconds,
        ) as client:
            return await client.get(path, headers=self._headers())

    @staticmethod
    def _raise_for_status(response: httpx.Response, context: str) -> None:
        if response.status_code == 200:
            return

        # GitHub signals rate limiting with 403 + remaining=0, not 429.
        if response.status_code in (403, 429):
            remaining = response.headers.get("x-ratelimit-remaining")
            if remaining == "0":
                reset = response.headers.get("x-ratelimit-reset")
                raise GitHubRateLimitError(
                    f"GitHub rate limit exhausted while fetching {context}. "
                    "Set MCP_GITHUB_TOKEN to raise the limit from 60/hr to 5000/hr.",
                    reset_at=int(reset) if reset else None,
                )

        if response.status_code == 404:
            raise GitHubNotFoundError(
                f"Not found: {context}. Check the repo, refs, and token permissions."
            )

        raise GitHubError(
            f"GitHub returned {response.status_code} for {context}: {response.text[:200]}"
        )

    async def get_diff(self, repo: str, base: str, head: str) -> Diff:
        """Fetch the unified diff between two refs.

        `repo` is "owner/name". `base` and `head` may be branches, tags or SHAs.
        """
        context = f"{repo} {base}...{head}"
        response = await self._request(f"/repos/{repo}/compare/{base}...{head}")
        self._raise_for_status(response, context)

        content = response.text
        truncated = len(content) > self._settings.max_diff_chars
        if truncated:
            content = content[: self._settings.max_diff_chars]

        return Diff(
            repo=repo,
            base=base,
            head=head,
            content=content,
            line_count=content.count("\n"),
            truncated=truncated,
        )
