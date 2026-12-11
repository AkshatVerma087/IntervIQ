"""The state all agent graphs share: ingest fills the repo part, interviews the rest."""

from typing import Any, TypedDict

from .ingest.profile import RepoProfile
from .interview.plan import Plan
from .platform.prompts import Difficulty


class InterviewState(TypedDict, total=False):
    # Repo: set by the caller; the Go backend has already cloned it (D8).
    repo_id: str  # repos.id, a UUID owned by the backend (D71)
    repo_url: str
    commit_sha: str
    repo_path: str
    # Ingest graph (AI Phase 3).
    chunk_count: int
    profile: RepoProfile
    # Interview graph (AI Phase 4). The caller sets the interview's choices.
    difficulty: Difficulty  # D74
    areas: list[str]  # D83
    max_questions: int  # D85: optional, within interview.yaml's max
    plan: Plan
    transcript: list[dict[str, Any]]
    evaluations: list[dict[str, Any]]
