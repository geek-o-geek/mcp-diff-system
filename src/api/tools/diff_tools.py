"""MCP tools. Phase 1 exposes exactly one.

Note this tool is synchronous from the caller's point of view — it does the
GitHub fetch inline and returns the diff. That is fine, because a GitHub API
call is a fast network round trip.

It is emphatically *not* fine for the summarize/review tools arriving in Phase
3, which call an LLM and can take 30-90 seconds. Those get the submit/poll job
treatment instead. Keeping get_diff synchronous is a deliberate choice, not an
oversight: the async job machinery is overhead, and overhead you don't need is
just complexity.
"""

from __future__ import annotations

from typing import Any

from src.api.clients.github_client import GitHubClient

_github = GitHubClient()


async def get_diff(repo: str, base: str, head: str) -> dict[str, Any]:
    """Fetch the unified diff between two refs in a public or accessible GitHub repo.

    Args:
        repo: Repository in "owner/name" form, e.g. "psf/requests".
        base: The ref to compare from — a branch, tag or commit SHA.
        head: The ref to compare to — a branch, tag or commit SHA.

    Returns:
        The unified diff text along with its line count and a truncation flag.
    """
    diff = await _github.get_diff(repo=repo, base=base, head=head)
    return {
        "repo": diff.repo,
        "base": diff.base,
        "head": diff.head,
        "line_count": diff.line_count,
        "truncated": diff.truncated,
        "diff": diff.content,
    }
