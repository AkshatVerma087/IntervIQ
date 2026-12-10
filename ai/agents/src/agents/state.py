"""The state all agent graphs share: ingest fills the repo part, interviews the rest."""

from typing import Any, TypedDict

from .ingest.profile import RepoProfile


class InterviewState(TypedDict, total=False):
    # Repo: set by the caller; the Go backend has already cloned it (D8).
    repo_id: str  # repos.id, a UUID owned by the backend (D71)
    repo_url: str
    commit_sha: str
    repo_path: str
    # Ingest graph (AI Phase 3).
    chunk_count: int
    profile: RepoProfile
    # Interview graph (AI Phase 4); their shapes are defined there.
    plan: list[dict[str, Any]]
    transcript: list[dict[str, Any]]
    evaluations: list[dict[str, Any]]
